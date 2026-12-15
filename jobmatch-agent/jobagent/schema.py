"""Pydantic models: the structured output contract for every match report.

Every match the agent shows is a MatchReport validated through these models
BEFORE display - invalid reports raise and are never shown. This is the
'forced structured output' requirement of the project.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


# --------------------------------------------------------------- preferences

class Preferences(BaseModel):
    """Per-user preference schema (persisted by memory.py)."""
    user: str
    role: str | None = None
    must_have_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    dealbreakers: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    seniority: Literal["junior", "mid", "senior", "lead"] | None = None
    work_type: Literal["full-time", "part-time", "contract", "internship"] | None = None
    min_salary: int | None = None

    model_config = ConfigDict(extra="forbid")

    def update(self, patch: "Preferences | None" = None, **kwargs) -> "Preferences":
        """Return a new Preferences with non-None fields of patch applied."""
        data = self.model_dump()
        if patch is not None:
            patch_data = patch.model_dump(exclude_unset=True, exclude_none=True)
            patch_data.pop("user", None)
            data.update(patch_data)
        data.update({k: v for k, v in kwargs.items() if k in data})
        return Preferences.model_validate(data)


# --------------------------------------------------------------- match report

class MatchReport(BaseModel):
    """One ranked job in a search response. Validated before display."""
    job_id: str
    title: str
    company: str
    location: str = ""
    fit_score: float = Field(ge=0.0, le=1.0)
    reasons: list[str] = Field(default_factory=list)          # why it matches
    warnings: list[str] = Field(default_factory=list)         # concerns incl. dealbreaker hits
    skills: list[str] = Field(default_factory=list)

    @field_validator("reasons", "warnings", "skills")
    @classmethod
    def _no_empty(cls, v):
        return [s.strip() for s in v if s and s.strip()]

    @field_validator("fit_score")
    @classmethod
    def _score01(cls, v: float) -> float:
        return round(float(v), 3)


class SearchResponse(BaseModel):
    """The response to one search_jobs tool call."""
    query: str
    filters: dict = Field(default_factory=dict)
    matches: list[MatchReport] = Field(default_factory=list)
    truncated: bool = False

    @property
    def top_match(self) -> MatchReport | None:
        return self.matches[0] if self.matches else None


# --------------------------------------------------------------- conversation

class ChatMessage(BaseModel):
    role: Literal["user", "agent", "tool"]
    content: str
    tool_name: str | None = None
    data: dict | None = None    # structured payload for the UI / evals (P3)
    ts: float | None = None


class ToolCallLog(BaseModel):
    """Audit log of one tool call - what P3's harness will replay."""
    tool: str
    args: dict = Field(default_factory=dict)
    ok: bool = False
    result_summary: str = ""
    ms: float = 0.0
