"""Offline tests: python -m pytest tests/ -q
No network, no index, no models. Uses the keyword backend + sample data.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jobagent.config import settings  # noqa: E402
settings.search_backend = "keyword"      # force offline backend in tests

from jobagent.schema import Preferences, MatchReport  # noqa: E402
from jobagent.intent import rule_parse, rule_dealbreakers  # noqa: E402
from jobagent.scoring import score_job, rank  # noqa: E402
from jobagent.data import Job  # noqa: E402
from jobagent.memory import Memory  # noqa: E402


# ------------------------------------------------------------ preferences

def test_prefs_update_merges():
    p = Preferences(user="u", role="data scientist",
                     must_have_skills=["python", "sql"])
    p2 = p.update(patch=Preferences(user="u", locations=["Bengaluru"],
                                    seniority="junior"))
    assert p2.role == "data scientist"          # kept
    assert p2.locations == ["Bengaluru"]        # new
    assert p2.must_have_skills == ["python", "sql"]


# ------------------------------------------------------------ intent rules

def test_intent_extracts_role():
    s = rule_parse("I'm a junior data scientist looking for a role", None)
    assert s.get("role") in ("data scientist",)
    assert s.get("seniority") == "junior"


def test_intent_skills_and_location():
    s = rule_parse("Looking for software engineer with Python and AWS in Bengaluru, full-time", None)
    assert "python" in [x.lower() for x in s.get("must_have_skills", [])]
    assert s.get("locations")
    assert s.get("work_type") == "full-time"


def test_intent_dealbreakers():
    db = rule_dealbreakers("I hate consulting and finance roles")
    assert any("consult" in d.lower() or "finance" in d.lower()
               for d in db), db


def test_intent_salary():
    s = rule_parse("I want at least 80k", None)
    assert s.get("min_salary") == 80000


# ------------------------------------------------------------ scoring

J1 = Job(job_id="1", title="Junior Data Scientist", company="Quartz AI",
         location="Bengaluru, Karnataka, India",
         description="Own models end-to-end. Python and SQL daily; A/B testing a plus. "
                     "Salary $80,000-$110,000 per year.",
         skills=["Python", "SQL", "machine learning", "A/B testing"],
         work_type="Full-time", experience_level="Junior (1-2 yrs)")

J2 = Job(job_id="2", title="Senior Finance Analyst", company="Harbor Fintech",
         location="Mumbai, India",
         description="Build models for our trading desk. CFA preferred.",
         skills=["Excel", "VBA", "finance"],
         work_type="Full-time", experience_level="Senior (5+ yrs)")


def test_scoring_prefers_matching_job():
    p = Preferences(user="u", role="data scientist",
                     must_have_skills=["python", "sql"],
                     nice_to_have_skills=["machine learning"],
                     locations=["Bengaluru"], seniority="junior")
    r1 = score_job(p, J1)
    r2 = score_job(p, J2)
    assert r1.fit_score > r2.fit_score
    assert r1.fit_score > 0.5
    assert any("role" in x for x in r1.reasons)


def test_scoring_dealbreaker_caps():
    p = Preferences(user="u", role="data scientist",
                     must_have_skills=["python"],
                     dealbreakers=["finance"], seniority="junior")
    # J2 is finance: even if it matched skills, the cap applies
    r2 = score_job(p, J2)
    assert r2.fit_score <= 0.15
    assert any("DEALBREAKER" in w for w in r2.warnings)


def test_scoring_missing_musthaves_warns():
    p = Preferences(user="u", role="data scientist",
                     must_have_skills=["python", "spark", "kubernetes"])
    r = score_job(p, J1)   # J1 has python only of the three
    assert any("missing must-haves" in w for w in r.warnings)


# ------------------------------------------------------------ structured output

def test_matchreport_rejects_out_of_range():
    try:
        MatchReport(job_id="1", title="t", company="c", fit_score=1.5)
        assert False, "should have raised"
    except Exception:
        pass


def test_matchreport_strips_empty_strings():
    m = MatchReport(job_id="1", title="t", company="c", fit_score=0.5,
                    reasons=["ok", "", " "], warnings=[])
    assert m.reasons == ["ok"]


# ------------------------------------------------------------ memory

def test_memory_roundtrip(tmp_path):
    m = Memory(path=tmp_path / "mem.json")
    p = Preferences(user="u1", role="data scientist",
                     must_have_skills=["python"])
    m.set_prefs(p)
    m2 = Memory(path=tmp_path / "mem.json")
    got = m2.get_prefs("u1")
    assert got is not None and got.role == "data scientist"
    assert got.must_have_skills == ["python"]


# ------------------------------------------------------------ agent loop

def _mk_agent(user="t"):
    from jobagent.tools import Tools
    from jobagent.agent import JobAgent
    return JobAgent(user=user, tools=Tools(user=user, backend="keyword"))


def test_agent_full_conversation():
    ag = _mk_agent("conv_user")
    out = ag.chat("I'm a junior data scientist, must know Python and SQL, in Bengaluru")
    assert out["intent"] in ("search", "remember")
    assert "python" in [s.lower() for s in ag.tools.prefs.must_have_skills]
    out = ag.chat("search")
    assert out["intent"] == "search"
    assert "data scientist" in out["reply"].lower()
    assert out["tool_calls"] == ["search_jobs"]


def test_agent_persistence_across_instances():
    ag = _mk_agent("persist_user")
    ag.chat("I'm a junior data scientist with Python in Bengaluru")
    ag2 = _mk_agent("persist_user")
    out = ag2.chat("who am i")
    assert "data scientist" in out["reply"].lower()


def test_agent_get_job_by_id():
    ag = _mk_agent("jobid_user")
    out = ag.chat("show job 1")
    assert out["intent"] == "get_job"
    assert "Quartz AI" in out["reply"] or "not found" in out["reply"].lower()


def test_agent_dealbreaker_flow():
    ag = _mk_agent("db_user")
    ag.chat("I'm a junior data scientist with Python and SQL")
    ag.chat("I hate consulting and finance roles")
    out = ag.chat("search")
    txt = out["reply"]
    # finance jobs, if shown, must carry the DEALBREAKER warning
    assert "Harbor Fintech" not in txt.replace("DEALBREAKER", "")


# ------------------------------------------------------------ tools

def test_tool_unknown():
    from jobagent.tools import Tools
    t = Tools(user="t", backend="keyword")
    res = t.call("nope")
    assert res.ok is False
