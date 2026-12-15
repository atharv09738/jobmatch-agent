"""Settings for the job-match agent (env-overridable)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:  # optional
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent.parent
P2_ROOT = ROOT.parent / "search"          # the sibling search-engine project


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


@dataclass
class Settings:
    # --- data (same raw input as the search project) ---
    data_dir: Path = field(default_factory=lambda: ROOT / "data")
    postings_path: Path = field(default_factory=lambda: Path(os.environ.get(
        "POSTINGS_PATH",
        str(ROOT / "data" / "postings.csv"))))
    # if the search project already prepared jobs_clean, reuse it:
    jobs_clean_path: Path = field(default_factory=lambda: Path(os.environ.get(
        "JOBS_CLEAN_PATH", str(ROOT / "data" / "jobs_clean.parquet"))))

    # --- memory ---
    memory_path: Path = field(default_factory=lambda: ROOT / "data" / "user_memory.json")

    # --- search backend ---
    # "auto" | "engine" | "keyword"  (auto = engine if importable else keyword)
    search_backend: str = field(default_factory=lambda: _env("SEARCH_BACKEND", "auto"))
    # path to the search-engine project (adds it to sys.path)
    engine_root: Path = field(default_factory=lambda: Path(_env(
        "ENGINE_ROOT", str(P2_ROOT))))

    # --- LLM (optional; agent works fully rule-based without it) ---
    llm_mode: str = field(default_factory=lambda: _env("LLM_MODE", "auto"))
    openai_api_key: str = field(default_factory=lambda: _env("OPENAI_API_KEY", ""))
    llm_model: str = field(default_factory=lambda: _env("LLM_MODEL", "gpt-4o-mini"))
    llm_base_url: str = field(default_factory=lambda: _env("LLM_BASE_URL", ""))

    # --- scoring ---
    weights: dict = field(default_factory=lambda: {
        # (weight name -> relative importance in fit score)
        "must_have_skills": 0.35,
        "nice_skills": 0.15,
        "title_match": 0.25,
        "seniority": 0.15,
        "location": 0.10,
    })

    @property
    def use_llm(self) -> bool:
        if self.llm_mode == "off":
            return False
        if self.llm_mode == "on":
            return True
        return bool(self.openai_api_key)  # auto: use if key present


settings = Settings()
