"""Anthropic calls: ad analysis, brand voice extraction, copy generation.

Everything here is optional at runtime. With no ANTHROPIC_API_KEY the
functions raise AIError immediately rather than half-working, and the tests
never reach the network.
"""

from __future__ import annotations

import json
import re
import threading

import anthropic
import httpx

from .. import pricing
from ..config import settings
from . import spend

# Thinking is on by default on the current models, and max_tokens caps
# thinking *plus* the response text together — so this budget has to cover
# both or a long script truncates mid-JSON. 16k is the ceiling that still
# stays clear of the SDK's non-streaming HTTP timeout.
MAX_TOKENS = 16000

# Arabic block, plus the Arabic supplement and extended ranges.
_ARABIC = re.compile(r"[؀-ۿݐ-ݿﭐ-ﷻﹰ-ﻼ]")


class AIError(RuntimeError):
    """The model could not be reached, or answered with something unusable."""


# Reused across calls: building a client per request threw away its
# connection pool, so every analysis paid a fresh TCP + TLS handshake.
_anthropic_clients: dict[str, anthropic.Anthropic] = {}
_http_client: httpx.Client | None = None
_clients_lock = threading.Lock()


def _client() -> anthropic.Anthropic:
    """One Anthropic client per API key, created on first use.

    Keyed by key so a changed (or re-blanked) credential takes effect at once.
    """
    if not settings.has_ai:
        raise AIError(settings.missing_key_message)
    key = settings.anthropic_api_key
    with _clients_lock:
        client = _anthropic_clients.get(key)
        if client is None:
            client = anthropic.Anthropic(api_key=key)
            _anthropic_clients.clear()  # a rotated key leaves no stale client behind
            _anthropic_clients[key] = client
        return client


def _http() -> httpx.Client:
    """Shared HTTP client for Gemini and Ollama. Timeouts are set per request."""
    global _http_client
    with _clients_lock:
        if _http_client is None or _http_client.is_closed:
            _http_client = httpx.Client()
        return _http_client


def _blocks(content: list[dict] | str) -> list[dict]:
    """Normalise to Anthropic-style content blocks, the internal format."""
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return content


def arabic_ratio(text: str | None) -> float:
    """Share of letters that are Arabic. Used to pick the analysis language."""
    if not text:
        return 0.0
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for ch in letters if _ARABIC.match(ch)) / len(letters)


def is_arabic(text: str | None, threshold: float = 0.35) -> bool:
    return arabic_ratio(text) >= threshold


def _schema(properties: dict[str, object]) -> dict:
    """Structured-output schemas must close off additionalProperties."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _string(description: str) -> dict:
    return {"type": "string", "description": description}


def _parse(text: str) -> dict:
    if not text.strip():
        raise AIError("The model returned an empty response.")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise AIError("The model returned malformed JSON.") from exc


def call_model(
    *,
    system: str,
    content: list[dict] | str,
    schema: dict,
    max_tokens: int = MAX_TOKENS,
    effort: str = "medium",
) -> dict:
    """One structured call against whichever provider is configured.

    Anthropic has no free tier, so the same call runs on Gemini's free tier or
    on a local Ollama instead — the rest of the app never knows which.
    """
    provider = settings.ai_provider
    # Refuse before paying if the input alone would cross a cap. Output size
    # is unknown until the answer arrives, so it is logged, not predicted.
    spend.ensure_budget("llm", _estimate_input_cost(provider, system, content))
    if provider == "gemini":
        return _call_gemini(system=system, content=content, schema=schema, max_tokens=max_tokens)
    if provider == "ollama":
        return _call_ollama(system=system, content=content, schema=schema)
    return _call_anthropic(
        system=system, content=content, schema=schema, max_tokens=max_tokens, effort=effort
    )


def _model_for(provider: str) -> str:
    if provider == "gemini":
        return settings.gemini_model
    if provider == "ollama":
        return settings.ollama_model
    return settings.anthropic_model


def _estimate_input_cost(provider: str, system: str, content: list[dict] | str) -> float:
    """Cheap pre-call estimate: ~4 characters per token, a flat cost per image."""
    tokens = len(system) // 4
    for block in _blocks(content):
        if block.get("type") == "text":
            tokens += len(block.get("text") or "") // 4
        elif block.get("type") == "image":
            tokens += pricing.IMAGE_TOKENS_ESTIMATE
    return pricing.cost_usd(provider, _model_for(provider), tokens, 0)


def _record_usage(provider: str, input_tokens: int | None, output_tokens: int | None) -> None:
    """Log one call. Providers that report no usage are logged with zero tokens."""
    tokens_in = int(input_tokens or 0)
    tokens_out = int(output_tokens or 0)
    model = _model_for(provider)
    spend.record(
        "llm",
        provider=provider,
        model=model,
        units=tokens_in + tokens_out,
        est_cost_usd=pricing.cost_usd(provider, model, tokens_in, tokens_out),
        ref=f"in={tokens_in} out={tokens_out}",
    )


def _call_anthropic(
    *, system: str, content: list[dict] | str, schema: dict, max_tokens: int, effort: str
) -> dict:
    """Structured outputs replace the old trick of prefilling an assistant turn
    with an opening brace — prefill is rejected on current models, and a
    schema is a stronger guarantee than a hint anyway.
    """
    client = _client()
    try:
        response = client.messages.create(
            model=settings.anthropic_model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": _blocks(content)}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        )
    except anthropic.APIStatusError as exc:
        raise AIError(f"Anthropic returned {exc.status_code}: {exc.message}") from exc
    except anthropic.APIConnectionError as exc:
        raise AIError("Could not reach the Anthropic API.") from exc

    # Logged before any refusal/truncation check: those answers are billed too.
    usage = getattr(response, "usage", None)
    _record_usage(
        "anthropic",
        getattr(usage, "input_tokens", 0) if usage is not None else 0,
        getattr(usage, "output_tokens", 0) if usage is not None else 0,
    )

    if response.stop_reason == "refusal":
        raise AIError("The model declined to analyse this content.")

    # A truncated answer is cut off mid-JSON, so without this check it would
    # surface as "malformed JSON" — blaming the model for a budget we set.
    if response.stop_reason == "max_tokens":
        raise AIError(
            "The answer ran out of room before it was finished. Try a shorter script "
            "or a narrower topic."
        )

    return _parse(next((block.text for block in response.content if block.type == "text"), ""))


# -- Free providers --------------------------------------------------------


def _gemini_schema(node: object) -> object:
    """Gemini's responseSchema is a narrower dialect than JSON Schema.

    additionalProperties is rejected outright, and enum is only meaningful on
    strings — an integer enum makes the whole schema invalid.
    """
    if isinstance(node, list):
        return [_gemini_schema(item) for item in node]
    if not isinstance(node, dict):
        return node

    cleaned = {k: v for k, v in node.items() if k != "additionalProperties"}
    if cleaned.get("type") == "integer":
        cleaned.pop("enum", None)
    return {key: _gemini_schema(value) for key, value in cleaned.items()}


def _gemini_parts(content: list[dict] | str) -> list[dict]:
    parts: list[dict] = []
    for block in _blocks(content):
        if block.get("type") == "text":
            parts.append({"text": block["text"]})
        elif block.get("type") == "image":
            source = block.get("source") or {}
            parts.append(
                {
                    "inline_data": {
                        "mime_type": source.get("media_type", "image/png"),
                        "data": source.get("data", ""),
                    }
                }
            )
    return parts


def _call_gemini(*, system: str, content: list[dict] | str, schema: dict, max_tokens: int) -> dict:
    if not settings.gemini_api_key:
        raise AIError(settings.missing_key_message)

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": _gemini_parts(content)}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": _gemini_schema(schema),
            "maxOutputTokens": max_tokens,
        },
    }

    try:
        response = _http().post(
            url,
            params={"key": settings.gemini_api_key},
            json=payload,
            timeout=httpx.Timeout(connect=20.0, read=180.0, write=60.0, pool=30.0),
        )
    except httpx.TimeoutException as exc:
        raise AIError("Gemini timed out.") from exc
    except httpx.HTTPError as exc:
        raise AIError(f"Could not reach Gemini: {exc}") from exc

    if response.status_code == 429:
        raise AIError("Gemini's free tier is rate-limited right now. Wait a minute and try again.")
    if response.status_code >= 400:
        raise AIError(f"Gemini returned {response.status_code}: {response.text[:300]}")

    body = response.json()
    usage = body.get("usageMetadata") or {}
    _record_usage("gemini", usage.get("promptTokenCount"), usage.get("candidatesTokenCount"))
    candidates = body.get("candidates") or []
    if not candidates:
        # A blocked prompt comes back with no candidate at all.
        reason = (body.get("promptFeedback") or {}).get("blockReason")
        raise AIError(f"Gemini declined the request{f' ({reason})' if reason else ''}.")

    candidate = candidates[0]
    if candidate.get("finishReason") == "MAX_TOKENS":
        raise AIError(
            "The answer ran out of room before it was finished. Try a shorter script "
            "or a narrower topic."
        )

    parts = (candidate.get("content") or {}).get("parts") or []
    return _parse("".join(part.get("text", "") for part in parts))


def _ollama_message(content: list[dict] | str) -> dict:
    """Ollama takes one text body plus a separate list of base64 images."""
    texts: list[str] = []
    images: list[str] = []
    for block in _blocks(content):
        if block.get("type") == "text":
            texts.append(block["text"])
        elif block.get("type") == "image":
            data = (block.get("source") or {}).get("data")
            if data:
                images.append(data)

    message: dict = {"role": "user", "content": "\n\n".join(texts)}
    if images:
        message["images"] = images
    return message


def _call_ollama(*, system: str, content: list[dict] | str, schema: dict) -> dict:
    message = _ollama_message(content)

    def send(with_images: bool) -> httpx.Response:
        payload_message = dict(message)
        if not with_images:
            payload_message.pop("images", None)
        return _http().post(
            f"{settings.ollama_host}/api/chat",
            json={
                "model": settings.ollama_model,
                "messages": [{"role": "system", "content": system}, payload_message],
                "format": schema,
                "stream": False,
                "options": {"num_ctx": 8192},
            },
            timeout=httpx.Timeout(connect=10.0, read=600.0, write=60.0, pool=30.0),
        )

    try:
        response = send(with_images=True)
        # Text-only models reject an images field. Losing the creative is far
        # better than losing the analysis, so drop them and try once more.
        if response.status_code >= 400 and "images" in message:
            response = send(with_images=False)
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise AIError(
            f"Ollama isn't reachable at {settings.ollama_host}. Start it with `ollama serve`."
        ) from exc
    except httpx.TimeoutException as exc:
        raise AIError("Ollama took too long. A smaller model will be quicker.") from exc
    except httpx.HTTPError as exc:
        raise AIError(f"Could not reach Ollama: {exc}") from exc

    if response.status_code == 404:
        raise AIError(
            f"Ollama has no model called {settings.ollama_model}. "
            f"Pull it first: ollama pull {settings.ollama_model}"
        )
    if response.status_code >= 400:
        raise AIError(f"Ollama returned {response.status_code}: {response.text[:300]}")

    body = response.json()
    _record_usage("ollama", body.get("prompt_eval_count"), body.get("eval_count"))
    return _parse((body.get("message") or {}).get("content", ""))


# --------------------------------------------------------------------------
# Ad analysis
# --------------------------------------------------------------------------

ANALYSIS_SCHEMA = _schema(
    {
        "hook_type": _string("The category of opening move: question, claim, offer, story, …"),
        "hook_line": _string("The opening line copied verbatim from the ad. Never translated."),
        "hook_score": {
            "type": "integer",
            "enum": list(range(1, 11)),
            "description": "How strong the hook is, 1 to 10.",
        },
        "why_it_works": _string("What this ad is doing well, in specifics, not adjectives."),
        "cta_type": _string("The kind of action requested: purchase, message, sign-up, …"),
        "cta_text": _string("The call to action as written in the ad."),
        "audience_type": _string("Who this is aimed at, inferred from copy and creative."),
        "emotional_trigger": _string("The feeling the ad is reaching for."),
        "ad_objective": _string("What the advertiser is buying: sales, leads, awareness, …"),
        "longevity_insight": _string(
            "What the days-running figure implies. Must state the number of days explicitly."
        ),
        "arabic_notes": _string(
            "Notes on the Arabic: dialect, register, code-switching. Empty string if none."
        ),
        "weakness": _string("The weakest part of the ad and why."),
        "steal_this": _string("The one transferable idea worth reusing."),
    }
)

ANALYSIS_SYSTEM = """You are a direct-response strategist who reads competitor ads for a living. \
You work in Egypt, Saudi Arabia and the UAE, and you are fluent in Egyptian and Gulf Arabic \
as well as English.

The ads you are given come from Meta's public Ad Library. Alongside each one you are told how \
many days it has been running. That figure matters: advertisers stop paying for ads that lose \
money, so an ad still live after months is very likely profitable. It is a proxy, not proof — \
say so if the number is small.

Rules:
- Quote the ad's own words verbatim. Never transliterate Arabic into Latin letters, and never \
translate quoted copy.
- Be specific. "Strong emotional hook" is worthless; name the emotion and the line that carries it.
- If you cannot tell something from the material, say so plainly rather than inventing it.
- You can see spend and revenue nowhere. Do not estimate them.
- longevity_insight must reference the days-running figure explicitly."""


def _language_instruction(ad: dict) -> str:
    body = f"{ad.get('body') or ''}\n{ad.get('title') or ''}"
    if is_arabic(body):
        return (
            "The ad is written in Arabic, so write every field of your analysis in Arabic. "
            "Keep product names and Latin-script brand names as they appear."
        )
    if arabic_ratio(body) > 0.1:
        return (
            "The ad mixes Arabic and English. Write your analysis in whichever language "
            "dominates the ad copy, and quote each line in its original script."
        )
    return "The ad is written in English, so write your analysis in English."


def build_analysis_prompt(ad: dict, images_attached: int) -> str:
    days = ad.get("days_running")
    lines = [
        _language_instruction(ad),
        "",
        "Here is the ad.",
        f"Advertiser: {ad.get('page_name') or 'unknown'}",
        f"Countries: {', '.join(ad.get('countries') or []) or 'unknown'}",
        f"Days running: {days if days is not None else 'unknown'}",
        f"Still active: {'yes' if ad.get('is_active') else 'no'}",
        f"Format: {ad.get('display_format') or ('video' if ad.get('video_url') else 'image')}",
        f"Call to action: {ad.get('cta_text') or ad.get('cta_type') or 'none shown'}",
        f"Landing page: {ad.get('link_url') or 'unknown'}",
        "",
        "Headline:",
        ad.get("title") or "(none)",
        "",
        "Body copy:",
        ad.get("body") or "(none)",
        "",
    ]
    if images_attached:
        lines.append(
            f"{images_attached} creative image(s) are attached above. "
            "Read them — the visual is half the ad."
        )
    else:
        lines.append(
            "No creative could be fetched for this ad, so judge the copy alone "
            "and say so where the visual would have mattered."
        )
    return "\n".join(lines)


def count_creatives(ad: dict) -> int:
    """Distinct creative URLs the scrape offered (the poster is often images[0])."""
    urls = {*(ad.get("image_urls") or [])}
    if ad.get("video_preview_image"):
        urls.add(ad["video_preview_image"])
    return len(urls)


def text_only_status(available: int, analysed: int) -> dict:
    """Say plainly when the model saw no creative, and why.

    The actor runs with scrapeAdDetails=false (cheaper). Creative URLs then
    come only from the search listing's snapshot; if Meta or the actor ever
    stops including them there, every analysis would quietly become
    text-only. This makes that visible instead of silent.
    """
    if analysed > 0:
        return {"text_only": False, "text_only_reason": None}
    reason = "no_creative_urls" if available == 0 else "fetch_failed"
    return {"text_only": True, "text_only_reason": reason}


def analyze_ad(ad: dict, image_blocks: list[dict] | None = None) -> dict:
    """Analyse one ad. Returns the structured critique plus provenance."""
    image_blocks = image_blocks or []
    prompt = build_analysis_prompt(ad, len(image_blocks))

    content: list[dict] = [*image_blocks, {"type": "text", "text": prompt}]
    analysis = call_model(
        system=ANALYSIS_SYSTEM,
        content=content,
        schema=ANALYSIS_SCHEMA,
        effort="medium",
    )

    # Count the images that actually reached the model, not the URLs offered —
    # otherwise the "text-only analysis" disclosure in the UI would be a lie.
    analysis["images_analysed"] = len(image_blocks)
    analysis["creatives_available"] = count_creatives(ad)
    analysis.update(text_only_status(analysis["creatives_available"], len(image_blocks)))
    analysis["language"] = "ar" if is_arabic(ad.get("body")) else "en"
    analysis["days_running"] = ad.get("days_running")
    analysis["model"] = settings.ai_model
    return analysis


# --------------------------------------------------------------------------
# Brand voice
# --------------------------------------------------------------------------

VOICE_SCHEMA = _schema(
    {
        "tone": _string("How the brand sounds. Two or three concrete adjectives, then why."),
        "language_pattern": _string(
            "Which language(s) it writes in and how it mixes them, including dialect."
        ),
        "formality": {
            "type": "integer",
            "enum": list(range(1, 11)),
            "description": "1 is street-casual, 10 is corporate-formal.",
        },
        "sentence_style": _string("Sentence length, rhythm, punctuation and emoji habits."),
        "recurring_phrases": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Phrases the brand actually reuses, quoted verbatim in the "
            "original script. Empty list if none recur.",
        },
        "cta_style": _string("How it asks for the click, quoting real examples."),
        "audience_language": _string(
            "The words the brand uses for its customer and their problem."
        ),
        "what_to_avoid": _string("What would sound wrong in this brand's mouth."),
        "summary": _string("The voice in three sentences, usable as a brief for a copywriter."),
        "aesthetic": _string("The visual and verbal mood, as far as the material shows it."),
        "target_audience": _string("Who this brand is talking to."),
        "key_messages": _string("The claims it keeps returning to."),
    }
)

VOICE_SYSTEM = """You are a copy strategist who reverse-engineers brand voice from a brand's \
own published words. You work across Egyptian and Gulf Arabic and English.

You are given whatever material could be collected. Some sources may be missing because the \
site blocked automated reading — that is normal, and you must work from what is present rather \
than guessing at the rest.

Rules:
- Quote the brand's actual words. Keep Arabic in Arabic; never transliterate.
- Describe the voice that is on the page, not the voice a brand in this category usually has.
- If the material is too thin to judge something, say so in that field instead of inventing it.
- Write your analysis in the language the brand itself writes in. If it writes in both, use the \
one it uses most and quote examples in their original script."""


def build_brand_voice(brand_name: str, sources: list[dict]) -> dict:
    """Derive a voice profile from whatever sources were readable."""
    usable = [s for s in sources if s.get("text", "").strip()]
    if not usable:
        raise AIError(
            "None of the sources could be read. Paste some of the brand's own copy and try again."
        )

    parts = [f"Brand: {brand_name or 'unnamed'}", ""]
    for source in sources:
        label = source.get("source", "source")
        if source.get("text", "").strip():
            parts += [
                f"--- {label} ({source.get('url') or source.get('title') or ''}) ---",
                source["text"],
                "",
            ]
        else:
            parts += [f"--- {label}: not readable — {source.get('note') or 'no content'} ---", ""]

    parts.append(
        "Build the voice profile from the readable material above. "
        f"{len(usable)} of {len(sources)} source(s) could be read."
    )

    profile = call_model(
        system=VOICE_SYSTEM,
        content="\n".join(parts),
        schema=VOICE_SCHEMA,
        effort="medium",
    )
    profile["sources_used"] = [s.get("source") for s in usable]
    profile["sources_blocked"] = [
        {"source": s.get("source"), "note": s.get("note")} for s in sources if s not in usable
    ]
    profile["model"] = settings.ai_model
    return profile


# --------------------------------------------------------------------------
# Generation
# --------------------------------------------------------------------------

HOOKS_SCHEMA = _schema(
    {
        "hooks": {
            "type": "array",
            "items": _schema(
                {
                    "line": _string("The hook itself, ready to use as the first line of the ad."),
                    "angle": _string("The angle in three or four words."),
                    "why": _string("Why this should stop the scroll for this audience."),
                }
            ),
            "description": "The hooks, strongest first.",
        },
        "language": _string("The language the hooks are written in: ar, en, or mixed."),
        "notes": _string("Anything the writer should know before using these. May be empty."),
    }
)

SCRIPT_SCHEMA = _schema(
    {
        "title": _string("A short internal name for this script."),
        "hook": _string("The opening line, spoken and on screen."),
        "duration_seconds": {
            "type": "integer",
            "enum": [15, 20, 30, 45, 60],
            "description": "Target runtime.",
        },
        "scenes": {
            "type": "array",
            "items": _schema(
                {
                    "timecode": _string("e.g. 0:00–0:03"),
                    "visual": _string("What the camera sees. Shootable on a phone."),
                    "voiceover": _string("What is said, in the brand's voice."),
                    "on_screen_text": _string("Text burned into the frame. May be empty."),
                }
            ),
            "description": "The shots in order.",
        },
        "cta": _string("The closing ask, in the brand's own CTA style."),
        "caption": _string("The post caption."),
        "hashtags": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Hashtags without the # symbol.",
        },
        "language": _string("The language the script is written in: ar, en, or mixed."),
    }
)

GENERATE_SYSTEM = """You are a direct-response copywriter for brands selling in Egypt, Saudi \
Arabia and the UAE. You write in Egyptian and Gulf Arabic as well as English.

You are given a brand's voice profile, derived from the brand's own published copy. Write as \
that brand — matching its tone, its formality, its sentence rhythm, its way of asking for the \
click. If the profile lists phrases the brand reuses, use them where they fit naturally.

You may also be given a competitor ad and its analysis. Use it for the structural idea only — \
the angle, the shape of the argument. Never copy its wording, its claims, or its offer.

Rules:
- Write in the brand's own language. If the brand writes in Arabic, write in Arabic; keep it in \
Arabic script and never transliterate.
- No invented statistics, prices, guarantees, medical claims or awards. If a number would \
strengthen the copy, write a placeholder in square brackets for the marketer to fill in.
- Concrete beats clever. Every line should be sayable out loud by a real person."""


def _brand_block(brand: dict | None) -> str:
    if not brand or not brand.get("extracted_voice"):
        return (
            "No brand voice profile has been captured yet. Write in a plain, concrete "
            "direct-response voice and avoid anything that sounds like stock ad copy."
        )
    voice = brand["extracted_voice"]
    lines = [f"Brand: {brand.get('brand_name') or 'unnamed'}", "Voice profile:"]
    for key in (
        "tone",
        "language_pattern",
        "formality",
        "sentence_style",
        "cta_style",
        "audience_language",
        "what_to_avoid",
        "summary",
    ):
        if voice.get(key) not in (None, ""):
            lines.append(f"- {key.replace('_', ' ')}: {voice[key]}")
    phrases = voice.get("recurring_phrases") or []
    if phrases:
        lines.append("- phrases the brand reuses: " + " | ".join(phrases))
    if brand.get("target_audience"):
        lines.append(f"- audience: {brand['target_audience']}")
    if brand.get("key_messages"):
        lines.append(f"- key messages: {brand['key_messages']}")
    return "\n".join(lines)


PLATFORM_GUIDANCE = {
    "instagram": (
        "Platform: Instagram Reels. Slightly more polished, caption does real work, "
        "the first frame has to hold on mute."
    ),
    "tiktok": (
        "Platform: TikTok. Native and unpolished, spoken-first, the hook lands in the first "
        "two seconds or not at all."
    ),
    "both": (
        "Platform: one cut for both Instagram Reels and TikTok. Keep it native enough for "
        "TikTok and clean enough for Reels."
    ),
}


def _seed_block(source_ad: dict | None, source_analysis: dict | None) -> str:
    if not source_ad:
        return ""
    lines = [
        "",
        "A competitor ad to learn the structure from — not to copy:",
        f"Advertiser: {source_ad.get('page_name')}",
        f"Days running: {source_ad.get('days_running')}",
        f"Copy: {source_ad.get('body') or '(none)'}",
    ]
    if source_analysis:
        for key in ("hook_type", "why_it_works", "emotional_trigger", "steal_this"):
            if source_analysis.get(key):
                lines.append(f"{key.replace('_', ' ')}: {source_analysis[key]}")
    return "\n".join(lines)


def generate_hooks(
    brand: dict | None,
    platform: str = "both",
    topic: str = "",
    count: int = 6,
    source_ad: dict | None = None,
    source_analysis: dict | None = None,
) -> dict:
    prompt = "\n".join(
        [
            _brand_block(brand),
            "",
            PLATFORM_GUIDANCE.get(platform, PLATFORM_GUIDANCE["both"]),
            "",
            f"Write {count} distinct opening hooks"
            + (f" for: {topic}" if topic.strip() else " for this brand's core offer")
            + ".",
            "Each one should take a different angle — do not write six versions of one idea.",
            _seed_block(source_ad, source_analysis),
        ]
    )
    return call_model(system=GENERATE_SYSTEM, content=prompt, schema=HOOKS_SCHEMA, effort="medium")


def generate_script(
    brand: dict | None,
    platform: str = "both",
    hook: str = "",
    topic: str = "",
    duration: int = 30,
    source_ad: dict | None = None,
    source_analysis: dict | None = None,
) -> dict:
    prompt = "\n".join(
        [
            _brand_block(brand),
            "",
            PLATFORM_GUIDANCE.get(platform, PLATFORM_GUIDANCE["both"]),
            "",
            f"Write a {duration}-second video script"
            + (f" about: {topic}" if topic.strip() else " for this brand's core offer")
            + ".",
            f"Open on this hook: {hook}" if hook.strip() else "Open on a hook of your own.",
            "Break it into shots a small team could film on a phone this week.",
            _seed_block(source_ad, source_analysis),
        ]
    )
    return call_model(system=GENERATE_SYSTEM, content=prompt, schema=SCRIPT_SCHEMA, effort="medium")
