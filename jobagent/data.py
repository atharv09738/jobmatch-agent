"""Dataset loading for the agent.

The agent and the search engine (the sibling 'search' project) share ONE
dataset. The loader resolves, in order:
  1. jobs_clean.parquet   - already prepared by the search project (best:
     titles normalised, skills canonical, dedup applied)
  2. postings.csv          - the raw Kaggle-LinkedIn-style input either
     project starts from
  3. a built-in 60-posting sample (data/sample_postings.csv, checked into
     the repo so every clone can run the demo with zero downloads)

Every row is normalised to a Job dataclass so the rest of the agent never
cares which source it came from.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field

import pandas as pd

from .config import settings


@dataclass
class Job:
    job_id: str
    title: str
    company: str
    location: str = ""
    description: str = ""
    skills: list[str] = field(default_factory=list)
    work_type: str = ""
    experience_level: str = ""

    @property
    def text(self) -> str:
        return " ".join([self.title, self.company, self.location,
                         " ".join(self.skills), self.description]).lower()


# column aliases, Kaggle-LinkedIn schema first (same as the search project)
ALIASES = {
    "job_id": ["job_id", "id"],
    "title": ["title", "job_title"],
    "company": ["company_name", "company", "employer"],
    "location": ["location", "job_location"],
    "description": ["description", "job_description"],
    "skills": ["skills_desc", "skills", "job_skills"],
    "work_type": ["formatted_work_type", "work_type"],
    "experience_level": ["formatted_experience_level", "experience_level"],
}


def _resolve(df: pd.DataFrame, name: str):
    for col in ALIASES.get(name, []):
        if col in df.columns:
            return df[col]
    return None


def _parse_skills(raw) -> list[str]:
    """skills arrive as: list | 'a,b,c' | 'a;b' | NaN."""
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return []
    if isinstance(raw, list):
        return [str(s).strip() for s in raw if str(s).strip()]
    s = str(raw).strip()
    if s.startswith("[") and s.endswith("]"):
        try:
            v = ast.literal_eval(s)
            if isinstance(v, list):
                return [str(x).strip() for x in v if str(x).strip()]
        except (ValueError, SyntaxError):
            pass
    parts = []
    for token in s.replace(";", ",").split(","):
        token = token.strip()
        if token and token.lower() not in {"nan", "none"}:
            parts.append(token)
    return parts


def _to_jobs(df: pd.DataFrame, source: str) -> list[Job]:
    jobs = []
    for i, row in df.iterrows():
        raw_id = _resolve(df, "job_id")
        job_id = str(row[raw_id.name]) if raw_id is not None else str(i)
        jobs.append(Job(
            job_id=job_id,
            title=str(row.get("title", "") or row.get("job_title", "") or ""),
            company=str(row.get("company_name", "") or row.get("company", "") or ""),
            location=str(row.get("location", "") or ""),
            description=str(row.get("description", "") or "")[:4000],
            skills=_parse_skills(row.get("skills_desc") or row.get("skills")),
            work_type=str(row.get("formatted_work_type", "") or ""),
            experience_level=str(row.get("formatted_experience_level", "") or ""),
        ))
    return jobs


def load_jobs() -> tuple[list[Job], str]:
    """Return (jobs, source). Raises RuntimeError if nothing usable exists."""
    cands: list[tuple[str, object]] = []

    # 1. jobs_clean from the search project (normalised, deduped)
    p = settings.jobs_clean_path
    if p.exists():
        try:
            cands.append(("jobs_clean.parquet", pd.read_parquet(p)))
        except Exception:
            pass
    # 2. postings.csv (raw)
    p = settings.postings_path
    if p.exists():
        try:
            cands.append(("postings.csv", pd.read_csv(p)))
        except Exception:
            pass
    # 3. built-in sample
    p = settings.data_dir / "sample_postings.csv"
    if p.exists():
        cands.append(("sample", pd.read_csv(p)))

    if not cands:
        raise RuntimeError(
            "no dataset found: expected jobs_clean.parquet, postings.csv or "
            "data/sample_postings.csv (run scripts/make_sample_data.py)")

    for source, df in cands:
        if df is None or len(df) == 0:
            continue
        df = df.fillna("") if len(df) < 5000 else df
        if "title" not in df.columns and "job_title" in df.columns:
            df = df.rename(columns={"job_title": "title"})
        if "company_name" in df.columns and "company" not in df.columns:
            df = df.rename(columns={"company_name": "company"})
        jobs = _to_jobs(df, source)
        if jobs:
            return jobs, source
    raise RuntimeError("dataset files exist but contain no usable rows")


def jobs_dataframe(jobs: list[Job]) -> pd.DataFrame:
    return pd.DataFrame([{
        "job_id": j.job_id, "title": j.title, "company": j.company,
        "location": j.location, "skills": ", ".join(j.skills),
        "work_type": j.work_type, "experience_level": j.experience_level,
        "description": j.description,
    } for j in jobs])
