"""HTTP backend for the search_jobs tool.

Calls the search-engine API (FastAPI on port 8000) instead of opening
the Qdrant index directly, so the agent and the engine's own services
can run at the same time (the embedded Qdrant store allows only one
open process). Same public surface as KeywordBackend / EngineBackend.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass

import requests

from .data import Job
from .search_backend import SearchHit


@dataclass
class ApiBackend:
    """Talks to GET /search and GET /health on the engine API."""

    name = "api"
    base_url: str = ""
    timeout: float = 300.0

    def __post_init__(self):
        self.base_url = self.base_url or os.environ.get(
            "SEARCH_API_URL", "http://localhost:8000").rstrip("/")
        try:
            health = requests.get(f"{self.base_url}/health", timeout=5)
            health.raise_for_status()
        except Exception as e:
            raise RuntimeError(
                f"Search API not reachable at {self.base_url} - "
                f"start it first: python -m uvicorn app.api:app --port 8000"
            ) from e

    def search(self, query: str, k: int = 10, filters: dict | None = None,
               user: str | None = None) -> list[SearchHit]:
        q = (query or "").strip()
        if not q:
            # the API rejects empty queries; any real word keeps it valid
            q = "job"
        params: dict = {"q": q, "k": k, "rerank": "true"}
        if user:
            params["user"] = user
        resp = requests.get(f"{self.base_url}/search", params=params,
                            timeout=self.timeout)
        resp.raise_for_status()
        hits: list[SearchHit] = []
        for h in resp.json().get("results", []):
            job = Job(
                job_id=str(h["doc_id"]),
                title=h.get("title", ""),
                company=h.get("company", ""),
                location=h.get("location", ""),
                description=h.get("description", ""),
                skills=[s.strip() for s in str(h.get("skills") or "")
                        .split(",") if s.strip()],
            )
            hits.append(SearchHit(doc_id=str(h["doc_id"]),
                                  score=float(h.get("score", 0.0)),
                                  source="engine", job=job))
        return hits

    def get_job(self, job_id: str) -> Job | None:
        """The API has no single-doc endpoint; scan a wide search instead."""
        hits = self.search("data", k=60)
        for h in hits:
            if h.doc_id == str(job_id):
                return h.job
        return None

    def n_docs(self) -> int:
        try:
            return int(requests.get(f"{self.base_url}/health",
                                    timeout=5).json().get("n_docs", 0))
        except Exception:
            return 0

    def close(self):
        pass
