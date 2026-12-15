"""The three tools the agent can call. Deterministic, logged, testable.

  search_jobs(query, filters) -> SearchResponse (validated Pydantic)
  get_job(job_id)             -> Job | None
  remember(prefs patch)       -> updated Preferences (persisted)

Each tool returns a ToolResult(ok, data, summary) so the agent loop can
render, log and (in P3) replay calls deterministically.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .config import settings
from .data import Job, load_jobs, jobs_dataframe
from .schema import (Preferences, MatchReport, SearchResponse,
                     ToolCallLog)
from .search_backend import get_backend, SearchHit
from .scoring import rank, score_job


@dataclass
class ToolResult:
    ok: bool
    tool: str
    summary: str = ""
    data: object = None
    log: ToolCallLog = field(default_factory=lambda: ToolCallLog(tool="", args={}))


class Tools:
    def __init__(self, user: str = "default", backend=None, memory=None):
        self.user = user
        if backend is None or isinstance(backend, str):
            self.backend = get_backend(backend)   # None -> auto; "name" -> that backend
        else:
            self.backend = backend
        from .memory import Memory
        self.memory = memory or Memory()
        self.prefs: Preferences = self.memory.get_prefs(user) or Preferences(user=user)
        self.call_log: list[ToolCallLog] = []

    # ------------------------------------------------------------ dispatch
    def call(self, name: str, **args) -> ToolResult:
        t0 = time.time()
        fn = getattr(self, f"_{name}", None)
        if fn is None:
            return ToolResult(ok=False, tool=name, summary=f"unknown tool {name}")
        try:
            res = fn(**args)
            ms = (time.time() - t0) * 1000
            res.log.ms = round(ms, 1)
            self.call_log.append(res.log)
            return res
        except Exception as e:
            return ToolResult(ok=False, tool=name, summary=f"error: {e}")

    # ------------------------------------------------------------ search
    def _search_jobs(self, query: str = "", filters: dict | None = None,
                     k: int = 5) -> ToolResult:
        filters = filters or {}
        merged = self.prefs.model_dump(exclude={"user"}, exclude_none=True)
        # explicit filters override remembered prefs for this call
        merged.update({x: y for x, y in filters.items() if y not in (None, [], "")})
        prefs_now = Preferences.model_validate({**merged, "user": self.user})

        hits = self.backend.search(query, k=max(k * 3, 15))
        jobs = [h.job for h in hits if h.job is not None]
        if not jobs and query:
            jobs = [h.job for h in self.backend.search("", k=15)]  # last resort

        reports = rank(prefs_now, jobs, limit=k)
        resp = SearchResponse(query=query, filters=filters, matches=reports,
                              truncated=len(reports) == k)
        n = len(resp.matches)
        top = resp.top_match
        summary = (f"{n} match(es)" +
                   (f", top: {top.title} @ {top.company} ({top.fit_score:.2f})"
                    if top else ""))
        log = ToolCallLog(tool="search_jobs", args={"query": query, "filters": filters},
                          ok=True, result_summary=summary)
        return ToolResult(ok=True, tool="search_jobs", data=resp, summary=summary, log=log)

    # ------------------------------------------------------------ get_job
    def _get_job(self, job_id: str) -> ToolResult:
        j = self.backend.get_job(str(job_id))
        if j is None:
            return ToolResult(ok=False, tool="get_job",
                              summary=f"job {job_id} not found",
                              log=ToolCallLog(tool="get_job", args={"job_id": job_id},
                                              ok=False, result_summary="not found"))
        report = score_job(self.prefs, j)
        log = ToolCallLog(tool="get_job", args={"job_id": job_id}, ok=True,
                          result_summary=f"{j.title} @ {j.company}")
        return ToolResult(ok=True, tool="get_job", data=report, summary=f"{j.title}", log=log)

    # ------------------------------------------------------------ remember
    def _remember(self, patch: dict | None = None, **kwargs) -> ToolResult:
        before = self.prefs.model_dump(exclude={"user"})
        self.prefs = self.prefs.update(**{k: v for k, v in (patch or {}).items()
                                          if k != "user"}, **kwargs)
        self.memory.set_prefs(self.prefs)
        changed = [k for k, v in self.prefs.model_dump(exclude={"user"}).items()
                   if v != before.get(k) and v not in (None, [], "")]
        summary = ("updated: " + ", ".join(changed)) if changed else "nothing new"
        log = ToolCallLog(tool="remember", args={**(patch or {}), **kwargs},
                          ok=True, result_summary=summary)
        return ToolResult(ok=True, tool="remember", data=self.prefs, summary=summary, log=log)
