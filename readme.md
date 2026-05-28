# TruthLens — AI Fact Checker

An end-to-end agentic AI pipeline that verifies whether images, videos, or articles are **real or fake**, using multimodal AI (Groq), SERP-based web verification, and intelligent caching.

---

## Architecture

```
User Input (Image / Video / Article URL)
        │
        ▼
┌─────────────────────────────────────────────────────┐
│  Agent 1: Input Processor                           │
│  • Handles image files, video files, article URLs   │
│  • Extracts frames from video (4 key frames)        │
│  • Scrapes article text via newspaper3k             │
│  • Outputs: structured payload with base64 frames   │
└──────────────────────┬──────────────────────────────┘
                       │
          ┌────────────▼─────────────────┐
          │  Cache Check                 │
          │  (SHA-256 hash of content)   │
          │  Only REAL results cached    │
          └────────────┬─────────────────┘
             Cache HIT │  Cache MISS
          ─────────────┘        │
          Return instantly      │
                                ▼
          ┌─────────────────────────────────────────────┐
          │  Agent 2: Vision & Content Analysis         │
          │  Model: meta-llama/llama-4-scout (Groq)     │
          │  • Multimodal deepfake detection            │
          │  • Manipulation artifact analysis           │
          │  • Claim extraction from content            │
          │  • Generates search queries for Agent 3     │
          └──────────────────┬──────────────────────────┘
                             │
          ┌──────────────────▼──────────────────────────┐
          │  Agent 3: Web Verification                  │
          │  • SERP API → Google Search                 │
          │  • Searches fact-checkers (Snopes etc.)     │
          │  • Scores evidence from trusted sources     │
          │  • Returns corroboration/contradiction      │
          └──────────────────┬──────────────────────────┘
                             │
          ┌──────────────────▼──────────────────────────┐
          │  Agent 4: Verdict Synthesis                 │
          │  Model: llama-3.3-70b-versatile (Groq)      │
          │  • Combines visual + web evidence           │
          │  • Produces: REAL / FAKE / LIKELY / ...     │
          │  • Confidence score (0–1)                   │
          │  • Human-readable explanation               │
          └──────────────────┬──────────────────────────┘
                             │
          ┌──────────────────▼──────────────────────────┐
          │  Result Assembly                            │
          │  • Cache if REAL (never cache FAKE)         │
          │  • Return JSON to UI                        │
          └─────────────────────────────────────────────┘
```

---

## Setup

### 1. Clone / navigate to project
```bash
cd factchecker
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure API keys
```bash
cp .env.example .env
# Edit .env and add:
#   GROQ_API_KEY=...   (from https://console.groq.com — free tier available)
#   SERP_API_KEY=...   (from https://serpapi.com — 100 free searches/month)
```

### 4. Run the app
```bash
python app.py
```

Open `http://localhost:5000` in your browser.

---

## Models Used

| Agent | Model | Purpose |
|-------|-------|---------|
| Analysis (Image/Video) | `meta-llama/llama-4-scout-17b-16e-instruct` | Multimodal vision + deepfake detection |
| Analysis (Article) | `llama-3.3-70b-versatile` | Text analysis + claim extraction |
| Verdict Synthesis | `llama-3.3-70b-versatile` | Evidence reasoning + final verdict |

All models run via **Groq** (cloud API, fast inference). No local model download needed.

> **M1 MacBook Air 8GB note**: Since this uses Groq's cloud API, there are no local GPU/RAM requirements. Everything runs remotely. The app itself is lightweight Python.

---

## Caching Behavior

- A **SHA-256 hash** of the input (file bytes or URL) is computed as the cache key
- Results are cached **only when verdict is REAL / LIKELY REAL**
- **FAKE, LIKELY FAKE, and UNVERIFIED results are never cached** (misinformation can change)
- Cache is stored in `cache/truth_cache.json`
- Cached results are served instantly (no API calls)

---

## File Structure

```
factchecker/
├── app.py                    # Flask web server
├── pipeline.py               # Main orchestrator
├── config.py                 # Config & constants
├── cache_manager.py          # Cache logic
├── requirements.txt
├── .env.example
├── agents/
│   ├── input_agent.py        # Agent 1: Input processing
│   ├── analysis_agent.py     # Agent 2: AI vision/text analysis
│   ├── verification_agent.py # Agent 3: SERP web verification
│   └── verdict_agent.py      # Agent 4: Verdict synthesis
├── cache/                    # Auto-created, stores truth_cache.json
├── uploads/                  # Temp upload dir (auto-cleaned)
└── templates/
    └── index.html            # Full UI
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Web UI |
| POST | `/api/analyze` | Analyze file or URL |
| GET | `/api/cache/stats` | Cache statistics |
| GET | `/api/health` | Health check |

**POST `/api/analyze`** accepts:
- `multipart/form-data` with `file` field (image or video)
- `application/json` with `{ "url": "https://..." }` (article or image URL)

---

## Verdict Types

| Verdict | Meaning |
|---------|---------|
| `REAL` | High confidence it's authentic |
| `LIKELY REAL` | Evidence leans real, some uncertainty |
| `UNVERIFIED` | Insufficient evidence either way |
| `LIKELY FAKE` | Evidence leans toward manipulation |
| `FAKE` | High confidence it's fake/manipulated |