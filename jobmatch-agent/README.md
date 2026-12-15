<div align="center">

# 🤖 jobmatch-agent

**Conversational job-match agent — the chat layer of the JobMatch suite**

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-REST_API-009485?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Chat_UI-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)

**The JobMatch suite** — **🤖 jobmatch-agent (you are here)** · [🔍 jobmatch-engine](https://github.com/atharv09738/jobmatch-engine) · [🧪 jobmatch-evals](https://github.com/atharv09738/jobmatch-evals)

*talk to your job search* ⭐

</div>

---

## What this is

**jobmatch-agent** is an AI chatbot that answers job-related questions. A user chats in natural language — *"find me data engineer roles in Pune, fintech is a dealbreaker"* — and the agent extracts structured preferences, calls its `search_jobs` tool to retrieve matching postings, and returns a **validated `MatchReport`**: ranked jobs with fit scores, human-readable reasons and explicit warnings. Preferences persist across the conversation, so follow-up questions like *"what about remote ones?"* build on what the agent already knows. Retrieval is powered by [🔍 jobmatch-engine](https://github.com/atharv09738/jobmatch-engine) (hybrid dense + BM25 search, RRF fusion, cross-encoder rerank, personalisation), with a built-in lexical fallback backend when the engine is not connected.

```mermaid
flowchart LR
    U(["👤 User"]) -->|"chat :8502"| AG["🤖 Agent API :8010<br/>MatchReport JSON"]
    AG -->|"search tool"| SE["🔍 Search API :8000<br/>hybrid dense + BM25 → RRF<br/>→ cross-encoder rerank"]
    SE --> DB[("Qdrant local store")]
    EV["🧪 Evals<br/>48 golden cases · judge · CI gate"] -.->|"scorecard"| AG

    style AG stroke-width:4px
```

**You are here:** the agent. It sits between the chat UI and the search engine, and it is the system [🧪 jobmatch-evals](https://github.com/atharv09738/jobmatch-evals) scores.

---

## ✨ Features

- 💬 **Chat interface** for job questions — natural-language in, structured matches out
- 🧾 **Validated `MatchReport` output** — a strict Pydantic contract (`job_id`, `title`, `company`, `location`, `fit_score`, `reasons`, `warnings`, `skills`), so downstream consumers always get the same shape
- 🧠 **Persistent preferences** — role, location, skills and dealbreakers extracted once are remembered across turns
- 🔍 **Retrieval powered by jobmatch-engine** — hybrid semantic + keyword search, reranked, personalised; plus a self-contained lexical backend as fallback
- 🔌 **Pluggable search backends** — `keyword` (built-in), `engine` (in-process via `ENGINE_ROOT`) and `api` (HTTP to the engine's REST API) share one public surface
- ⚡ **FastAPI REST API** — agent endpoint on port 8010 with Swagger docs
- 🖥️ **Streamlit web UI** — the chat window, on its own port so it never blocks the API

## 🛠️ Tech Stack

| Layer | Tool |
|---|---|
| Language | Python 3.11 |
| Agent API | FastAPI + Uvicorn |
| Chat UI | Streamlit |
| Output contract | Pydantic (`MatchReport`) |
| Retrieval | [🔍 jobmatch-engine](https://github.com/atharv09738/jobmatch-engine) (hybrid search, rerank, personalisation) |

## 🧾 The output contract

Every answer the agent produces is a validated `MatchReport`, which is also the exact input [🧪 jobmatch-evals](https://github.com/atharv09738/jobmatch-evals) consumes — the agent's JSON drops into the harness without transformation:

| Field | Meaning |
|---|---|
| `job_id` | posting id in the shared 60-posting corpus |
| `title`, `company`, `location` | posting basics |
| `fit_score` | match score for this user |
| `reasons` | why this job matches the extracted preferences |
| `warnings` | explicit flags, e.g. `DEALBREAKER: fintech` |
| `skills` | skills listed on the posting |

## 📦 Setup (one time)

> ⚠️ Set up the search engine first — see the [🔍 jobmatch-engine README](https://github.com/atharv09738/jobmatch-engine).
> Clone both repos into the same folder.

```powershell
cd jobmatch-agent
pip install -r requirements.txt
```

💡 If `'python'` is not recognized → use `py` instead.

## 🚀 Run

**Terminal 1 — API:**

```powershell
cd jobmatch-agent
$env:ENGINE_ROOT = "C:\Users\athar\Desktop\jobmatch-engine"   # adjust to where you cloned the engine
python -m uvicorn app.api:app --port 8010
```

**Terminal 2 — UI:**

```powershell
cd jobmatch-agent
$env:ENGINE_ROOT = "C:\Users\athar\Desktop\jobmatch-engine"
python -m streamlit run app\streamlit_app.py --server.port 8502
```

👉 Open <http://localhost:8502> in the browser. 🎉

## 🔗 ENGINE_ROOT integration

`ENGINE_ROOT` is an environment variable that points to the **jobmatch-engine** project folder:

- the agent loads the search engine from that path 📂
- it must be set in **every** terminal where the agent runs ⚠️
- with the engine connected, `search_jobs` uses hybrid semantic search; without it, the agent falls back to its built-in lexical backend

## 🌐 Ports

| Service | Port | Link |
|---|---|---|
| 🤖 Agent API | 8010 | <http://localhost:8010/docs> |
| 💬 Agent UI | 8502 | <http://localhost:8502> |
| 🔍 Search API (engine) | 8000 | <http://localhost:8000/docs> |
| 🔎 Search UI (engine) | 8501 | <http://localhost:8501> |

## 💬 Example conversation

```text
User:   find me data engineer roles in Pune, fintech is a dealbreaker
Agent:  3 matches. Top pick: Data Engineer at Meridian Analytics (Pune, Remote-ok)
        fit 0.82 — reasons: role matches "data engineer"; location Pune;
        skills Spark, Airflow, SQL all in your profile.
        1 posting from Harbor Fintech was excluded (DEALBREAKER: fintech).

User:   what about junior ones?
Agent:  kept Pune + no-fintech, added seniority=junior → 2 matches…
```

Behind the scenes each turn: extract/update preferences → call `search_jobs` → rerank and filter (dealbreakers emit `warnings`) → return a validated `MatchReport`. The project ships with a 12-turn demo transcript (10 tool calls) — the same transcript [🧪 jobmatch-evals](https://github.com/atharv09738/jobmatch-evals) uses for provenance.

## 🧪 Quality — measured, not vibes

[🧪 jobmatch-evals](https://github.com/atharv09738/jobmatch-evals) scores this agent on 48 hand-labelled golden cases with an LLM-as-judge rubric and retrieval metrics (P@5, Recall@5, MRR, Hit@5), and runs it all in CI. It found and fixed one real bug in this agent's dealbreaker matcher — 24 unflagged violations → **0** — see [`patches/jobagent_dealbreaker_fix.patch`](https://github.com/atharv09738/jobmatch-evals/blob/main/patches/jobagent_dealbreaker_fix.patch) and the scorecard in that repo.

## 📂 Project structure

```
jobmatch-agent/
  app/
    api.py             FastAPI agent endpoint (port 8010)
    streamlit_app.py   chat UI (port 8502)
  jobagent/
    schema.py          MatchReport + preference models (Pydantic)
    scoring.py         fit scoring / dealbreaker logic
    agent.py           conversation loop + tool orchestration
    intent.py          preference extraction from chat
    tools.py           the search_jobs tool
    search_backend.py  keyword | engine | api backends (get_backend factory)
    api_backend.py     HTTP backend - talks to the engine REST API
    memory.py          persistent user preferences
    data.py            posting loading
    config.py          env-driven settings
  scripts/
    chat.py            terminal chat
    run_demo.py        12-turn demo runner
    make_sample_data.py  corpus generator
  tests/
    test_agent.py      agent tests
  data/
    postings.csv       shared 60-posting corpus (consumed by the engine too)
    demo_transcript.json  demo provenance (used by jobmatch-evals)
```

## 🧯 Troubleshooting

| Symptom | Cause & fix |
|---|---|
| Agent answers without semantic results / can't find the engine | `ENGINE_ROOT` is not set in this terminal — set it (see above) and restart the API. It must be set in **every** terminal. |
| `Search API not reachable at http://localhost:8000` (api backend) | Start the engine first: `python -m uvicorn app.api:app --port 8000` in the engine folder. |
| `Storage folder ...data\qdrant is already accessed by another instance` | The engine's Qdrant store is open elsewhere. Keep **one** engine API terminal running and let the agent/UI talk to it over HTTP. |
| Port already in use (8010 / 8502) | `netstat -ano \| findstr :8010`, then `taskkill /PID <pid> /F`, or use another port. |
| `'python'` is not recognized | Use `py`. |

---

<div align="center">

**JobMatch suite** — **🤖 jobmatch-agent** · [🔍 jobmatch-engine](https://github.com/atharv09738/jobmatch-engine) · [🧪 jobmatch-evals](https://github.com/atharv09738/jobmatch-evals)

⭐ *talk to your job search* ⭐

</div>
