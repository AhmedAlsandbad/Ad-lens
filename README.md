# Ad Lens

Find competitor ads that have been running long enough to be paying for
themselves, pull them apart, and write new copy in your own voice.

The premise is simple: advertisers stop paying for ads that lose money. An ad
still running after 90 days is very likely profitable. Ad longevity is a free,
public proxy for ad performance — and it is the only signal this tool ranks on.

Built for Egypt, Saudi Arabia and the UAE, where ad copy is frequently Arabic
and often mixes Arabic and English in the same ad.

Four screens: **Search · Swipe file · Brand DNA · Generate**.

---

## Quickstart

```bash
./run.sh
```

Installs what is missing, starts both servers, and prints the URL. Re-running
is safe — it never overwrites your `.env`. Ctrl-C stops both.

Open <http://localhost:5173>.

<details>
<summary>Or run the two halves yourself</summary>

```bash
cp .env.example .env          # then fill in the two keys (both optional to start)

python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && uvicorn app.main:app --reload --port 8000

# second terminal
cd frontend && npm install && npm run dev
```

On Windows, use WSL or run these two commands directly — `run.sh` is bash.
</details>

With no keys at all the app still runs: search falls back to a bundled offline
sample and the AI screens tell you plainly that they need a key.

`.env` is gitignored. Never commit real keys.

## Running it for free

Nothing here has to be paid for.

**Search** — Apify's free plan includes about **$5 of credit a month**. At
roughly $0.75 per 1,000 ads that is a few thousand ads a month, which is more
than most people search. Just add `APIFY_TOKEN`.

**The AI screens** — Anthropic has no free tier, so the model calls are
provider-agnostic. Pick one in `.env`:

| `AI_PROVIDER` | Cost | Notes |
|---|---|---|
| `anthropic` (default) | paid | Best quality. |
| `gemini` | **free tier** | Reads creative, good Arabic. Key: <https://aistudio.google.com/apikey> |
| `ollama` | **free, local** | No account, works offline. Slower, and quality depends on the model. |

```bash
# Gemini's free tier
AI_PROVIDER=gemini
GEMINI_API_KEY=...

# or entirely on your own machine
AI_PROVIDER=ollama          # then: ollama pull qwen2.5:7b
```

Ollama needs no key at all — `/health` reports it as configured and
reachability is discovered on the first call. For it to read the creative as
well as the copy, pull a vision model (`llama3.2-vision`); with a text-only
model the images are dropped automatically and the analysis says so rather
than pretending it saw them.

### All settings

| Variable | Where to get it | Needed for |
|---|---|---|
| `APIFY_TOKEN` | <https://console.apify.com> → Settings → API tokens | Live ad search |
| `APIFY_ACTOR` | defaults to `curious_coder/facebook-ads-library-scraper` | Live ad search |
| `AI_PROVIDER` | `anthropic` \| `gemini` \| `ollama` | Which model answers |
| `ANTHROPIC_API_KEY` | <https://console.anthropic.com> | `AI_PROVIDER=anthropic` |
| `GEMINI_API_KEY` | <https://aistudio.google.com/apikey> | `AI_PROVIDER=gemini` |
| `OLLAMA_HOST` / `OLLAMA_MODEL` | defaults to `localhost:11434` / `qwen2.5:7b` | `AI_PROVIDER=ollama` |
| `DATABASE_URL` | defaults to `sqlite:///./app.db` | — |

---

## What it costs

| Action | Cost |
|---|---|
| Search, 50 ads | ≈ $0.04 |
| Search, 1,000 ads | ≈ $0.75 |
| Analyse one ad | a few cents |
| Re-open an analysed ad | free — it's cached |

Scrape depth is always an explicit choice, and **no search ever runs on page
load**. Nothing is spent without a click.

Optional hard caps: set `APIFY_DAILY_BUDGET_USD`, `APIFY_MONTHLY_BUDGET_USD`,
`LLM_DAILY_BUDGET_USD` or `LLM_MONTHLY_BUDGET_USD` in `.env` (empty = unlimited).
A search or AI call that would cross one is refused before it runs (HTTP 402,
with the cap named in the message). Every paid action is logged with an
estimated cost; the header shows today's spend, and `GET /api/spend` returns
today and this month by kind. AI prices live in `backend/app/pricing.py` and
can be overridden with `LLM_PRICES_JSON`.

---

## Why a scraper and not Meta's API

Meta's official Graph API `ads_archive` endpoint only returns non-political ads
that reached the EU. For ordinary commercial ads in Egypt, Saudi Arabia or the
UAE it returns nothing at all. That is documented Meta behaviour, not a bug to
work around, so this tool reads the public Ad Library website through an Apify
actor instead.

Two consequences worth knowing:

- **The actor takes search URLs, not ad ids.** There is no fetch-one-ad-by-id
  endpoint, so every ad a search returns is persisted immediately (`scraped_ad`).
  Without that, Save and Analyse would 404 on every live result.
- **Creative URLs are signed and expire.** They are stored and reused
  byte-for-byte; editing any signature parameter turns the image into a 403.
  An older saved ad can lose its images. The copy, tags and analysis remain.

---

## Design notes worth keeping

- **Ranked, never filtered.** A search for `perfume` in Egypt returns ads
  written entirely in Arabic (عطور) that contain no Latin characters. Dropping
  results that "don't match the query" would delete the most relevant local ads,
  so relevance only ever decides the order.
- **Active is the default status**, matching the Ad Library's own default, so
  counts agree with what you see in your own browser.
- **Analysis reads the creative.** Claude cannot fetch a Facebook CDN image by
  URL — its fetcher honours robots.txt and the CDN disallows it — so the backend
  downloads the bytes and sends base64. The UI reports how many images actually
  reached the model, not how many were offered.
- **Arabic stays Arabic.** Never transliterated, never translated. Analysis of
  an Arabic ad comes back in Arabic. Text direction is set per line, not per
  block, because bilingual ads are the norm.
- **Blocked sources degrade.** Brand DNA has three inputs; a site behind
  Cloudflare answering `429` is a gap in the evidence, not a fatal error. It
  fails only when nothing at all is readable.

## What this tool cannot see

- **Spend, revenue and ROAS are not public.** They are never estimated here. A
  guess dressed as a number is worse than no number.
- **Longevity is a proxy, not proof.** A brand can run a losing ad out of
  stubbornness or brand budget.
- **Results are a sample** of the archive at the depth you chose.
- **The 50,000+ figure is a sentinel**, not a count. It is rendered as
  "50,000+", never as a precise number.

---

## Conduct

This reads Meta's public Ad Library — data Meta publishes deliberately for
transparency. It stays that way: robots.txt is respected, `Retry-After` is
honoured, no attempt is made to defeat bot protection, and scraped creative is
never presented as your own.

---

## Development

```bash
cd backend && ruff check . && pytest      # offline and free: conftest blanks both keys
cd frontend && npm run build
python backend/scripts/make_sample_ads.py # regenerate the offline snapshot
```

The test suite blanks `APIFY_TOKEN` and `ANTHROPIC_API_KEY` in `conftest.py` on
purpose. A suite that hits the paid scraper and the paid model API on every run
costs money and takes a minute — and is therefore a suite nobody runs.

### Layout

```
backend/
  app/
    models.py            five tables; scraped_ad and ad_analysis_cache are load-bearing
    services/
      apify.py           search-URL builder + scraper client
      dates.py           epoch/ISO parsing — the first value that parses wins
      relevance.py       rank, never drop
      normalize.py       raw scraper item → flat ad
      media.py           creative → base64 image blocks
      ai.py              every Anthropic call
      brand_scrape.py    website/Instagram/document readers that degrade
    routers/             ads · swipe · brand · generate
  scripts/make_sample_ads.py
frontend/src/
  components/            AdCard, AnalysisDrawer, BiText (per-line direction), …
  pages/                 Search · Swipe · Brand · Generate
```

### API

```
GET    /health
GET    /api/ads/search       ?q &country &format &sort &status &limit
POST   /api/ads/{id}/save    ?tags
GET    /api/ads/{id}/analyze ?refresh
GET    /api/swipe/           ?tag &sort
GET    /api/swipe/tags
PATCH  /api/swipe/{id}/tags
PATCH  /api/swipe/{id}/notes
DELETE /api/swipe/{id}
GET    /api/brand/
POST   /api/brand/extract/website | /instagram | /document
POST   /api/brand/build
PUT    /api/brand/
POST   /api/generate/hooks | /script
GET    /api/generate/scripts | /scripts/{id}
```

Export is browser print-to-PDF against a print stylesheet: the browser already
shapes and right-aligns Arabic correctly, which a server-side PDF writer would
have to reimplement with font embedding and bidi handling.
