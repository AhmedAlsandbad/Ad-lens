"""Reading a brand's own materials: website, Instagram, uploaded documents.

Brand DNA has three inputs and none of them is guaranteed. Sites sit behind
Cloudflare and answer 429 with Retry-After: 60; Instagram blocks scrapers as
a matter of course. A refusing source is a gap in the evidence, not a fatal
error — every reader here returns a result object with a `blocked` flag and a
note, and the caller builds from whatever is left.

Conduct: robots.txt is honoured, a short Retry-After is waited out once, and
nothing here tries to defeat bot protection.
"""

from __future__ import annotations

import io
import re
import time
from collections import Counter
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

USER_AGENT = "AdLensBot/0.1 (+brand voice research; contact: local user)"
TIMEOUT = httpx.Timeout(10.0, read=20.0)

# A Retry-After longer than this is reported rather than waited out — a
# request handler must never sleep for a minute.
MAX_RETRY_AFTER_SECONDS = 5
MAX_TEXT_CHARS = 20_000

_HEX = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})\b")
_WHITESPACE = re.compile(r"\n{3,}")

# Near-black, near-white and pure greys say nothing about a brand.
_UNINTERESTING = {"#fff", "#ffffff", "#000", "#000000", "#f5f5f5", "#eee", "#eeeeee", "#ccc"}

# Attributes that actually carry a colour, as opposed to anything that merely
# starts with a hash.
_COLOR_ATTRIBUTES = ("style", "fill", "stroke", "color", "bgcolor", "stop-color")


def _result(source: str, **kwargs) -> dict:
    base = {
        "source": source,
        "ok": False,
        "blocked": False,
        "status": None,
        "note": "",
        "text": "",
        "chars": 0,
        "colors": [],
        "title": None,
        "url": None,
    }
    base.update(kwargs)
    base["chars"] = len(base["text"])
    base["ok"] = bool(base["text"].strip())
    return base


def normalise_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    return url


def robots_allows(url: str, client: httpx.Client) -> bool:
    """Check robots.txt before reading a page. Unreachable robots means allowed."""
    parsed = urlparse(url)
    robots_url = urljoin(f"{parsed.scheme}://{parsed.netloc}", "/robots.txt")
    try:
        response = client.get(robots_url, headers={"User-Agent": USER_AGENT})
        if response.status_code != 200:
            return True
        parser = RobotFileParser()
        parser.parse(response.text.splitlines())
        return parser.can_fetch(USER_AGENT, url)
    except httpx.HTTPError:
        return True


def _retry_after_seconds(response: httpx.Response) -> int | None:
    raw = response.headers.get("retry-after")
    if not raw:
        return None
    try:
        return int(float(raw.strip()))
    except ValueError:
        return None


def _soup(html: str | BeautifulSoup) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser") if isinstance(html, (str, bytes)) else html


def extract_text(html: str | BeautifulSoup) -> tuple[str, str | None]:
    """Readable copy and the page title.

    Accepts raw HTML or an already-parsed soup. A soup passed in is modified
    (scripts and styles are removed), so read colours from it first.
    """
    soup = _soup(html)
    for tag in soup(["script", "style", "noscript", "svg", "iframe"]):
        tag.decompose()

    title = soup.title.string.strip() if soup.title and soup.title.string else None

    chunks: list[str] = []
    for element in soup.find_all(
        ["h1", "h2", "h3", "h4", "p", "li", "blockquote", "button", "a", "span"]
    ):
        text = element.get_text(" ", strip=True)
        if text and 2 < len(text) < 600:
            chunks.append(text)

    seen: set[str] = set()
    lines = [c for c in chunks if not (c in seen or seen.add(c))]
    return _WHITESPACE.sub("\n\n", "\n".join(lines))[:MAX_TEXT_CHARS], title


def extract_colors(html: str | BeautifulSoup, limit: int = 6) -> list[str]:
    """Pull the brand's own hex colours out of its stylesheets and style attributes.

    Read from the page rather than asked of the model: a colour palette is a
    fact about the site, and a guessed one would be worse than none. Which is
    also why only colour-bearing contexts are scanned — over raw HTML,
    `href="#facade"` is six hex characters and would be reported as a brand
    colour that nobody chose.

    Accepts raw HTML or an already-parsed soup; the soup is not modified.
    """
    soup = _soup(html)

    fragments: list[str] = [tag.get_text() for tag in soup.find_all("style")]
    for element in soup.find_all(True):
        for attribute in _COLOR_ATTRIBUTES:
            value = element.attrs.get(attribute)
            if isinstance(value, str):
                fragments.append(value)
            elif isinstance(value, list):
                fragments.append(" ".join(str(item) for item in value))

    counts = Counter(
        match.group(0).lower() for fragment in fragments for match in _HEX.finditer(fragment)
    )
    return [colour for colour, _ in counts.most_common(limit * 4) if colour not in _UNINTERESTING][
        :limit
    ]


def read_page(url: str, source: str = "website") -> dict:
    """Fetch one page. Never raises — a blocked source is data, not a failure."""
    url = normalise_url(url)
    if not url:
        return _result(source, note="No URL given.", url=url)

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en,ar;q=0.9",
    }

    with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
        if not robots_allows(url, client):
            return _result(
                source,
                blocked=True,
                url=url,
                note="robots.txt asks crawlers not to read this page, so it was left alone.",
            )

        attempts = 0
        while True:
            attempts += 1
            try:
                response = client.get(url, headers=headers)
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                # Never arrived — safe to try again.
                if attempts < 3:
                    time.sleep(attempts)
                    continue
                return _result(source, url=url, blocked=True, note=f"Could not connect: {exc}")
            except httpx.HTTPError as exc:
                return _result(source, url=url, blocked=True, note=f"Request failed: {exc}")

            if response.status_code == 429:
                wait = _retry_after_seconds(response)
                # Honour a short Retry-After exactly once. A 60-second wait is
                # reported back instead — no request handler should sleep that long.
                if wait is not None and wait <= MAX_RETRY_AFTER_SECONDS and attempts == 1:
                    time.sleep(wait)
                    continue
                return _result(
                    source,
                    blocked=True,
                    status=429,
                    url=url,
                    note=(
                        f"Rate-limited (429){f', asked to wait {wait}s' if wait else ''}. "
                        "Skipped rather than hammered — paste the copy in by hand instead."
                    ),
                )

            if response.status_code in (401, 403):
                return _result(
                    source,
                    blocked=True,
                    status=response.status_code,
                    url=url,
                    note=(
                        f"Blocked by bot protection ({response.status_code}). "
                        "No attempt was made to work around it."
                    ),
                )

            if response.status_code >= 400:
                return _result(
                    source,
                    blocked=True,
                    status=response.status_code,
                    url=url,
                    note=f"The page returned {response.status_code}.",
                )

            # Parse once. Colours first: extract_text strips <style> tags,
            # which is exactly where most of the palette lives.
            soup = BeautifulSoup(response.text, "html.parser")
            colors = extract_colors(soup)
            text, title = extract_text(soup)
            note = "" if text.strip() else "The page loaded but carried no readable text."
            return _result(
                source,
                status=response.status_code,
                url=url,
                text=text,
                title=title,
                colors=colors,
                blocked=not text.strip(),
                note=note,
            )


def read_instagram(url: str) -> dict:
    """Instagram blocks scrapers routinely. Degrade, never crash."""
    result = read_page(url, source="instagram")
    if result["blocked"] and not result["note"]:
        result["note"] = "Instagram did not serve readable content."
    if result["blocked"]:
        result["note"] += (
            " Instagram blocks automated readers as a matter of course — paste a few captions "
            "into the document box instead."
        )
    return result


def read_document(filename: str, raw: bytes) -> dict:
    """Read an uploaded PDF, DOCX or plain-text file."""
    name = (filename or "").lower()

    try:
        if name.endswith(".pdf"):
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        elif name.endswith(".docx"):
            import docx

            document = docx.Document(io.BytesIO(raw))
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        elif name.endswith((".txt", ".md", ".csv")):
            text = raw.decode("utf-8", errors="replace")
        else:
            return _result(
                "document",
                blocked=True,
                note="Unsupported file type. Upload a PDF, DOCX or TXT.",
                title=filename,
            )
    except Exception as exc:  # noqa: BLE001 - a broken upload must not 500
        return _result("document", blocked=True, note=f"Could not read the file: {exc}")

    text = _WHITESPACE.sub("\n\n", text).strip()[:MAX_TEXT_CHARS]
    return _result(
        "document",
        text=text,
        title=filename,
        blocked=not text,
        note="" if text else "No text could be extracted from that file.",
    )
