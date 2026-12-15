"""FastAPI service. Run: uvicorn app.api:app --port 8010"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jobagent.agent import JobAgent  # noqa: E402
from jobagent.memory import Memory  # noqa: E402

app = FastAPI(title="Job-Match Agent", version="1.0")


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    user: str = "default"


class ChatOut(BaseModel):
    reply: str
    intent: str
    tool_calls: list[str]
    ms: float
    backend: str


_agents: dict[str, JobAgent] = {}
_memory = Memory()


def get_agent(user: str) -> JobAgent:
    if user not in _agents:
        _agents[user] = JobAgent(user=user, memory=_memory)
    return _agents[user]


@app.post("/chat", response_model=ChatOut)
def chat(req: ChatIn):
    agent = get_agent(req.user)
    out = agent.chat(req.text)
    return ChatOut(reply=out["reply"], intent=out["intent"],
                   tool_calls=out["tool_calls"], ms=out["ms"],
                   backend=out["backend"])


@app.get("/prefs/{user}")
def prefs(user: str):
    p = _memory.get_prefs(user)
    if p is None:
        raise HTTPException(404, "unknown user")
    return p


@app.get("/health")
def health():
    return {"status": "ok", "users": _memory.known_users()}


@app.get("/transcript/{user}")
def transcript(user: str):
    agent = get_agent(user)
    return {"messages": [m.model_dump() for m in agent.history]}
