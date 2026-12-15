<div align="center">

# 🤖 jobmatch-agent

**A conversational job-match agent that remembers what you want and explains every match.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-REST_API-009485?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Chat_UI-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white)](https://docs.pydantic.dev/)
[![Tests](https://img.shields.io/badge/tests-16_passing-brightgreen)](tests/test_agent.py)

**The JobMatch system** — **🤖 jobmatch-agent (you are here)** · [🔍 jobmatch-search-engine](https://github.com/atharv09738/jobmatch-search-engine) · [🧪 jobmatch-llm-eval-harness](https://github.com/atharv09738/jobmatch-llm-eval-harness)

</div>

---

## What this is

**Layer 1 of 3 in the JobMatch system.** You chat in plain English ("junior data scientist in Bengaluru, no consulting"), and the agent:

1. **extracts** your preferences (role, skills, locations, seniority, work type, salary floor, dealbreakers),
2. **remembers** them per user, across turns and across restarts,
3. **searches** a job-postings dataset through a `search_jobs` tool,
4. **scores** each posting against your preferences and returns ranked matches with human-readable *reasons* and explicit *warnings*.

Every match is a `MatchReport`, a strict Pydantic model validated **before** anything is shown. An invalid report raises and is never displayed.

It works out of the box with a built-in keyword search and no API key. Plug in the [search engine](https://github.com/atharv09738/jobmatch-search-engine) for hybrid semantic retrieval, and optionally an OpenAI-compatible key for LLM intent parsing and a one-line summary.

```mermaid
flowchart LR
    U(["👤 You"]) -->|"chat"| UI["💬 Streamlit UI :8502<br/>or CLI / REST :8010"]
    UI --> AG["🤖 JobAgent<br/>intent → tools → reply"]
    AG --> MEM[("data/user_memory.json<br/>persistent preferences")]
    AG -->|"search_jobs"| BE{"search backend"}
    BE -->|"engine"| SE["🔍 jobmatch-search-engine<br/>(in-process via ENGINE_ROOT)"]
    BE -->|"api"| SA["🔍 Search API :8000"]
    BE -->|"keyword"| KW["built-in keyword scorer"]
    AG --> SC["scoring.py<br/>fit score + reasons + warnings"]
    SC --> MR["✅ MatchReport (Pydantic)"]
    EV["🧪 eval harness"] -.->|"scores MatchReport JSON"| MR
```

## ✨ Features

- 💬 **Plain-English chat** for job search, with a terminal client, a Streamlit UI and a REST API
- 🧠 **Persistent preferences**: role, must-have and nice-to-have skills, locations, seniority, work type, minimum salary, dealbreakers. Stored per user in `data/user_memory.json`
- 🧾 **Validated `MatchReport`**: `job_id`, `title`, `company`, `location`, `fit_score` (0–1), `reasons`, `warnings`, `skills`
- ⚠️ **Dealbreakers are never silent**: a hit caps the score at 0.15 and adds a `DEALBREAKER:` warning
- 🔌 **Interchangeable search backends**: `engine`, `api`, `keyword`. One `SearchHit` contract, so the agent and tests don't care which is active
- 🔍 **Explainable scoring**: a deterministic weighted formula, so every number traces to a reason line
- 🛠️ **Three audited tools**: `search_jobs`, `get_job`, `remember`. Each call is logged with arguments, result summary and latency
- 🪄 **Optional LLM layer**: JSON-constrained intent parsing and a one-sentence result summary. Falls back to rules on any failure
- ⚡ **FastAPI** service with Swagger docs · 🖥️ **Streamlit** chat UI · ⌨️ **CLI** chat

## 🛠️ Tech stack

| Area | Technology |
|---|---|
| Language | Python 3.10+ |
| API | FastAPI + Uvicorn (port **8010**) |
| UI | Streamlit (port **8502**) |
| Validation | Pydantic v2: `Preferences`, `MatchReport`, `SearchResponse`, `ToolCallLog` |
| Data | pandas (CSV / parquet loading) |
| Search | Built-in keyword backend · [jobmatch-search-engine](https://github.com/atharv09738/jobmatch-search-engine) (in-process or over HTTP via `requests`) |
| LLM (optional) | `openai` SDK, any OpenAI-compatible endpoint |
| Testing | pytest |

## 📦 Setup

```powershell
git clone https://github.com/atharv09738/jobmatch-agent.git
cd jobmatch-agent
pip install -r requirements.txt
```

💡 If `python` is not recognised, use `py` instead.

That's all you need to run the agent. Without a search engine it uses the **keyword backend** over the bundled 60-posting dataset (`data/postings.csv`).

## 🚀 Run

**Quickest check: terminal chat**

```powershell
python scripts\chat.py --user me
```

**Streamlit chat UI**

```powershell
python -m streamlit run app\streamlit_app.py --server.port 8502
```

👉 Open <http://localhost:8502>

**REST API**

```powershell
python -m uvicorn app.api:app --port 8010
```

👉 Swagger docs at <http://localhost:8010/docs>

## 🔗 Connecting the search engine

The agent picks its search backend with `SEARCH_BACKEND` (default `auto`):

| `SEARCH_BACKEND` | What it does | When to use it |
|---|---|---|
| `auto` *(default)* | Tries `engine` → `api` → `keyword`, using the first that works | Normal use |
| `engine` | Imports the search engine **in-process** (hybrid dense + BM25, rerank, personalisation) | Engine installed locally, its API **not** running |
| `api` | Calls the engine's REST API over HTTP (`SEARCH_API_URL`, default `http://localhost:8000`) | Engine API is already running |
| `keyword` | Built-in lexical scorer, no extra dependencies | Demos, tests, no engine |

**Option A: in-process** (`ENGINE_ROOT`)

Clone both repos side by side, set up the engine (see its README), then in **every** terminal that runs the agent:

```powershell
$env:ENGINE_ROOT = (Resolve-Path ..\jobmatch-search-engine).Path
python -m uvicorn app.api:app --port 8010
```

The engine's own dependencies (`qdrant-client`, `rank-bm25`, `sentence-transformers`, `torch`) must be installed in the same Python environment.

**Option B: over HTTP** (recommended when the engine API is running)

The engine's embedded Qdrant store only allows **one** process at a time. If the engine API is already running, opening the store in-process from the agent fails with a lock error. Use the API backend instead:

```powershell
# terminal 1: in the engine repo
python -m uvicorn app.api:app --port 8000

# terminal 2: in this repo
$env:SEARCH_BACKEND = "api"
python -m streamlit run app\streamlit_app.py --server.port 8502
```

> Check the `backend=` tag under each reply in the UI (or the `backend` field from the API) to see which backend answered. `keyword` means the fallback was used.

## 💬 Talking to the agent

| You say | What happens |
|---|---|
| `I'm a junior data scientist` | Extracts and remembers role + seniority, then searches |
| `I must know Python and SQL, I'd love machine learning` | Remembers must-have and nice-to-have skills |
| `I'm based in Bengaluru, full-time only` | Remembers location and work type |
| `I hate consulting and finance roles` · `no finance jobs please` | Adds dealbreakers (new ones merge into the list) |
| `search` · `find senior python roles in Pune` | Runs `search_jobs` using the query plus everything remembered |
| `show job 880003` | `get_job`: one posting scored against your preferences |
| `what do you know about me?` | Prints your stored preferences |
| `forget dealbreakers` · `forget role` · `forget everything` | Clears that field, or all of it |
| `help` | Shows what the agent can do |

### Example: the shipped demo transcript

From `data/demo_transcript.json` (keyword backend). Replies lightly trimmed.

```text
You:   I'm a junior data scientist looking for my first proper role
Agent: Top matches (of 5):
       1. [0.81] Junior data scientist — Brightpay (Hyderabad, Telangana, India)
            why: role matches 'data scientist'; seniority junior matches
       ...

You:   I must know Python and SQL, and I'd love machine learning or A/B testing
Agent: Top matches (of 5):
       1. [0.96] Associate data scientist — Delta Logistics (Gurugram, Haryana, India)
       ...

You:   I'm based in Bengaluru, and I want full-time only
Agent: Noted: work_type=full-time; locations=Bengaluru. Say 'search' when you want matches.

You:   I hate consulting and finance roles
Agent: Noted: dealbreakers=consulting, finance. Say 'search' when you want matches.

You:   search for me
Agent: 1. [1.00] Associate data scientist — Sable Systems (Bengaluru, Karnataka, India)
       2. [0.90] Associate data scientist — Delta Logistics (Gurugram, Haryana, India)
            ! outside your locations (Bengaluru)
       ...

You:   what do you know about me
Agent: Here's what I have:
         role: data scientist
         must-have skills: python, sql
         locations: Bengaluru
         seniority: junior
         work type: full-time
         dealbreakers: consulting; finance
```

The transcript also includes a restart test: a fresh agent instance still returns the same stored preferences.

Regenerate it with `python scripts\run_demo.py`.

## 🧾 The `MatchReport` contract

An illustrative report for one posting:

```json
{
  "job_id": "880051",
  "title": "Associate data scientist",
  "company": "Sable Systems",
  "location": "Bengaluru, Karnataka, India",
  "fit_score": 1.0,
  "reasons": [
    "role matches 'data scientist'",
    "seniority junior matches",
    "location Bengaluru matches",
    "must-have skills present: python, sql"
  ],
  "warnings": [],
  "skills": ["Python", "SQL", "PyTorch", "A/B testing", "Tableau"]
}
```

- `fit_score` is bounded to `0.0–1.0` and rounded to 3 decimals
- empty strings are stripped from `reasons`, `warnings` and `skills`
- `reasons` and `warnings` are capped at 4 lines each, `skills` at 8

This is the exact JSON shape the [eval harness](https://github.com/atharv09738/jobmatch-llm-eval-harness) scores.

## 🧮 How the fit score works

`scoring.py` is deterministic: a weighted sum, then dealbreakers.

| Component | Weight | Notes |
|---|---:|---|
| Must-have skills | 0.35 | share of your must-haves found in the posting's skills / text |
| Role / title match | 0.25 | word overlap with the title, partial credit from the description |
| Nice-to-have skills | 0.15 | share present in the posting |
| Seniority | 0.15 | exact match scores full; neighbouring levels get partial credit plus a warning |
| Location | 0.10 | match scores full; remote postings get partial credit; otherwise 0 plus a warning |

- **Dealbreakers** cap the score at **0.15** and add `DEALBREAKER: …`
- **Missing must-haves** and **salary below your floor** are always surfaced as warnings
- Weights live in `jobagent/config.py` and can be tuned in one place

## ⚙️ Configuration

All settings are environment variables (a `.env` file is loaded if `python-dotenv` is installed).

| Variable | Default | Purpose |
|---|---|---|
| `SEARCH_BACKEND` | `auto` | `auto` · `engine` · `api` · `keyword` |
| `ENGINE_ROOT` | `../search` | Path to the search-engine repo (for the in-process backend) |
| `SEARCH_API_URL` | `http://localhost:8000` | Engine API address (for the `api` backend) |
| `POSTINGS_PATH` | `data/postings.csv` | Raw postings file |
| `JOBS_CLEAN_PATH` | `data/jobs_clean.parquet` | Prepared postings, used first if present |
| `LLM_MODE` | `auto` | `on` · `off` · `auto` (on only when a key is set) |
| `OPENAI_API_KEY` | – | Enables the optional LLM layer |
| `LLM_MODEL` | `gpt-4o-mini` | Model for intent parsing and summaries |
| `LLM_BASE_URL` | – | Any OpenAI-compatible endpoint |

The LLM layer is optional. To enable it, install the SDK (`pip install openai`) and set `OPENAI_API_KEY`. Without it the agent is fully rule-based and deterministic.

## 🌐 Ports

| Service | Port | Link |
|---|---|---|
| 🤖 Agent API | 8010 | <http://localhost:8010/docs> |
| 💬 Agent UI | 8502 | <http://localhost:8502> |
| 🔍 Search API (engine) | 8000 | <http://localhost:8000/docs> |
| 🔎 Search UI (engine) | 8501 | <http://localhost:8501> |

## 📡 REST API

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/chat` | One chat turn. Body: `{"text": "...", "user": "me"}` |
| `GET` | `/prefs/{user}` | The preferences stored for a user (404 if unknown) |
| `GET` | `/transcript/{user}` | The in-memory message history of the current session |
| `GET` | `/health` | Status and known users |

```powershell
Invoke-RestMethod -Method Post -Uri "http://localhost:8010/chat" `
  -Body '{"text":"junior data scientist in Bengaluru, no fintech","user":"me"}' `
  -ContentType "application/json"

Invoke-RestMethod "http://localhost:8010/prefs/me"
```

`POST /chat` returns:

```json
{
  "reply": "Top matches (of 5): ...",
  "intent": "search",
  "tool_calls": ["search_jobs"],
  "ms": 4.6,
  "backend": "keyword"
}
```

## 🧪 Tests

```powershell
pip install pytest
python -m pytest tests -q
```

16 tests cover preference merging, intent and slot extraction, scoring and dealbreaker caps, `MatchReport` validation, memory round-trips, persistence across agent instances, and the full conversation flow.

## ⚠️ Known limitations

- **Dealbreakers are only checked against a posting's title, skills and location.** Dealbreaker terms that appear only in the description or company name are not seen by the matcher. The eval harness found this and ships a drop-in fix: [`patches/jobagent_dealbreaker_fix.patch`](https://github.com/atharv09738/jobmatch-llm-eval-harness/blob/main/patches/jobagent_dealbreaker_fix.patch).
- **Intent parsing is rule-based by default**, so unusual phrasing may not be understood. The optional LLM layer widens coverage.
- **The `api` backend's `get_job` scans a wide search**, because the engine API has no single-document endpoint.
- **Memory is a plain JSON file**, which is fine for a demo but not meant for concurrent multi-user production use.
- The bundled dataset is a **60-posting sample**, so results show the pipeline working, not coverage of a real job market.

## 📂 Project structure

```
jobmatch-agent/
├── app/
│   ├── api.py               FastAPI service: /chat /prefs /transcript /health
│   └── streamlit_app.py     chat UI (runs the agent in-process)
├── jobagent/
│   ├── agent.py             conversation loop: parse → remember → tool → reply
│   ├── intent.py            preference / intent extraction (rules, optional LLM)
│   ├── tools.py             search_jobs · get_job · remember (+ call log)
│   ├── scoring.py           deterministic fit score, reasons, warnings
│   ├── schema.py            Preferences · MatchReport · SearchResponse (Pydantic)
│   ├── memory.py            persistent per-user preferences (JSON)
│   ├── search_backend.py    keyword / engine backends + get_backend() factory
│   ├── api_backend.py       HTTP backend for the engine's REST API
│   ├── data.py              posting loading and normalisation
│   └── config.py            env-driven settings and score weights
├── scripts/
│   ├── chat.py              terminal chat
│   ├── run_demo.py          scripted 12-turn demo + restart test
│   └── make_sample_data.py  generator for the 60-posting sample
├── tests/test_agent.py      16 tests
├── data/
│   ├── postings.csv         shared 60-posting corpus (the engine reads it too)
│   └── demo_transcript.json demo run, used by the eval harness
└── requirements.txt
```

## 🔗 The JobMatch system

| # | Repo | Role |
|---|---|---|
| 1 | **jobmatch-agent** (this repo) | 💬 conversational layer: chat, memory, `MatchReport` |
| 2 | [jobmatch-search-engine](https://github.com/atharv09738/jobmatch-search-engine) | 🔍 retrieval layer: hybrid dense + BM25, RRF, cross-encoder rerank, personalisation |
| 3 | [jobmatch-llm-eval-harness](https://github.com/atharv09738/jobmatch-llm-eval-harness) | 🧪 quality layer: golden cases, LLM judge, retrieval metrics, CI gate |

- The agent reaches the engine through `ENGINE_ROOT` (in-process) or `SEARCH_BACKEND=api` (HTTP).
- The harness scores this agent's `MatchReport` output and uses `data/demo_transcript.json` as provenance.

## 🧯 Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Replies show `backend=keyword` but you wanted semantic search | `ENGINE_ROOT` isn't set in **this** terminal (set it in every terminal), or the engine isn't installed or its index isn't built. Check the engine's README |
| `Storage folder ...data\qdrant is already accessed by another instance` | The engine's embedded Qdrant store is open in another process. Keep only one process on it: start the engine API and use `SEARCH_BACKEND=api` |
| `Search API not reachable at http://localhost:8000` | Start the engine API first: `python -m uvicorn app.api:app --port 8000` in the engine repo |
| First semantic search is slow or times out | One-time download of the embedding and reranker models in the engine. Let it finish, then retry |
| Port already in use (8010 / 8502) | `netstat -ano \| findstr :8010`, then `taskkill /PID <pid> /F`, or pick another port |
| `python` is not recognised | Use `py` |

---

<div align="center">

**JobMatch system** · **🤖 jobmatch-agent** · [🔍 jobmatch-search-engine](https://github.com/atharv09738/jobmatch-search-engine) · [🧪 jobmatch-llm-eval-harness](https://github.com/atharv09738/jobmatch-llm-eval-harness)

</div>
