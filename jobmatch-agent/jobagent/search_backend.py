"""The search_jobs backend, with two interchangeable implementations:

  EngineBackend   - imports the sibling search project (jobsearch.SearchEngine:
                     hybrid dense+BM25 retrieval, reranker, personalisation).
                     This is the P1<->P2 integration point: the agent's tool
                     call becomes a query against the P2 index.
  KeywordBackend   - self-contained fallback: scored keyword match over the
                     shared dataset. No numpy/qdrant needed; runs anywhere.
  ApiBackend        - talks to the engine's REST API over HTTP (uvicorn on
                     port 8000) instead of opening the Qdrant store directly,
                     so the API server and the agent can run at the same time.

All three return the same SearchHit list, so the agent and tests are identical
regardless of which is active. `get_backend()` picks: settings.search_backend,
or auto (engine if importable, else keyword).
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass

from .config import settings
from .data import Job, load_jobs, jobs_dataframe


@dataclass
class SearchHit:
    doc_id: str          # job_id in the dataset
    score: float
    source: str          # "engine" | "keyword"
    job: Job | None = None


# ------------------------------------------------------------------ keyword

class KeywordBackend:
    """Deterministic fallback: title/company/location/skill matching.

    score = 0.45*title_overlap + 0.25*skills_overlap + 0.15*company
            + 0.10*location + 0.05*description, scaled to 0..1.
    """
    name = "keyword"

    def __init__(self, jobs: list[Job] | None = None, source: str = ""):
        self._jobs, self._source = (jobs, source) if jobs else load_jobs()
        self._index = {j.job_id: j for j in self._jobs}

    def search(self, query: str, k: int = 10, filters: dict | None = None,
               user: str | None = None) -> list[SearchHit]:
        q = _tokenize(query)
        if not q:
            return []
        hits = []
        for j in self._jobs:
            title_t = set(_tokenize(j.title))
            skill_t = set(_tokenize(" ".join(j.skills)))
            loc_t = set(_tokenize(j.location))
            comp_t = set(_tokenize(j.company))
            desc_t = set(_tokenize(j.description[:1500]))
            s = (0.45 * _overlap(q, title_t)
                 + 0.25 * _overlap(q, skill_t)
                 + 0.15 * _overlap(q, comp_t)
                 + 0.10 * _overlap(q, loc_t)
                 + 0.05 * _overlap(q, desc_t))
            if s <= 0:
                continue
            hits.append(SearchHit(doc_id=j.job_id, score=round(s, 4),
                                  source="keyword", job=j))
        hits.sort(key=lambda h: -h.score)
        return hits[:k]

    def get_job(self, job_id: str) -> Job | None:
        return self._index.get(job_id)

    def n_docs(self) -> int:
        return len(self._jobs)

    def close(self):
        pass


def _tokenize(text: str) -> list[str]:
    return [t for t in str(text).lower().replace("_", " ").split()
            if len(t) > 1 and t not in {"in", "at", "of", "and", "the", "a"}]


def _overlap(q: list[str], field_tokens: set[str]) -> float:
    if not q or not field_tokens:
        return 0.0
    hits = sum(1 for t in q if t in field_tokens)
    return hits / len(q)


# ------------------------------------------------------------------ engine

class EngineBackend:
    """Thin adapter over the sibling search project's SearchEngine.

    The engine's SearchHit already carries title/company/location/skills/
    description from the Qdrant payload, so search results are converted
    directly. `get_job` accepts both the original job_id ('880003') and the
    row index the engine uses as Qdrant point id ('56').
    """
    name = "engine"

    def __init__(self, engine_root: str | None = None):
        root = str(engine_root or settings.engine_root)
        if root not in sys.path:
            sys.path.insert(0, root)
        from jobsearch.search import SearchEngine  # noqa: E402

        self.engine = SearchEngine()
        self._jobs: dict[str, Job] = {}
        self._load_jobs()

    # ---- one-time read of the prepared parquet for get_job lookups
    def _load_jobs(self):
        from jobsearch.config import settings as p2settings
        import pandas as pd
        df = pd.read_parquet(p2settings.processed_path)
        for idx, rec in enumerate(df.to_dict("records")):
            skills_raw = rec.get("skill_list", rec.get("skills", ""))
            if skills_raw is None:
                skills_raw = []
            if isinstance(skills_raw, str):
                skills_raw = [s.strip() for s in skills_raw.split(",") if s.strip()]
            job = Job(
                job_id=str(rec.get("job_id", idx)),
                title=str(rec.get("title", "") or ""),
                company=str(rec.get("company", "") or ""),
                location=str(rec.get("location", "") or ""),
                description=str(rec.get("description_clean",
                                        rec.get("description", "")) or "")[:4000],
                skills=[str(s) for s in skills_raw],
                work_type=str(rec.get("work_type", "") or ""),
                experience_level=str(rec.get("exp_level", "") or ""),
            )
            self._jobs[job.job_id] = job
            self._jobs[str(idx)] = job          # engine doc_ids are row indices

    def search(self, query: str, k: int = 10, filters: dict | None = None,
               user: str | None = None) -> list[SearchHit]:
        out = self.engine.search(query, k=k, rerank=True, user=user)
        hits = []
        for h in out["results"]:
            j = self._jobs.get(str(h.doc_id)) or Job(
                job_id=str(h.doc_id), title=h.title, company=h.company,
                location=h.location, description=h.description,
                skills=[s.strip() for s in str(h.skills or "").split(",") if s.strip()])
            hits.append(SearchHit(doc_id=str(h.doc_id), score=float(h.score),
                                  source="engine", job=j))
        return hits

    def get_job(self, job_id: str) -> Job | None:
        return self._jobs.get(str(job_id))

    def n_docs(self) -> int:
        return len({id(j) for j in self._jobs.values()})

    def close(self):
        try:
            self.engine.close()
        except Exception:
            pass


# ------------------------------------------------------------------ factory

def get_backend(backend: str | None = None):
    mode = (backend or settings.search_backend or "auto").lower()
    if mode == "keyword":
        return KeywordBackend()
    if mode == "engine":
        return EngineBackend()
    if mode == "api":
        return ApiBackend()  # lazy import: avoids the search_backend <-> api_backend cycle
    # auto: in-process engine -> HTTP api -> lexical fallback
    try:
        return EngineBackend()
    except Exception:
        try:
            return ApiBackend()
        except Exception:
            return KeywordBackend()
