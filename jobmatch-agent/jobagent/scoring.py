"""Deterministic fit scoring: preferences x posting -> MatchReport.

score = w_skills*must_have + w_nice*nice + w_title*role + w_senior*seniority
        + w_loc*location, then dealbreakers cap the score and add warnings.

Every number is explainable: the reasons/warnings lines show which term
contributed, so P3's evals can check reason faithfulness against this code.
"""
from __future__ import annotations

import re

from .config import settings
from .data import Job
from .schema import MatchReport, Preferences

STOP = {"in", "at", "of", "and", "the", "a", "with", "for", "to"}


def _tok(s: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9+#.]+", str(s).lower()) if len(t) > 1} - STOP


def _skill_terms(skills: list[str]) -> set[str]:
    out: set[str] = set()
    for sk in skills:
        out |= _tok(sk)
    return out


def score_job(prefs: Preferences, job: Job) -> MatchReport:
    w = settings.weights
    reasons: list[str] = []
    warnings: list[str] = []

    # ---- skills: must-have
    job_skills = _skill_terms(job.skills) or _tok(" ".join(job.skills))
    doc_text = _tok(job.title + " " + job.description[:2000])
    have, missing = [], []
    if prefs.must_have_skills:
        for s in prefs.must_have_skills:
            st = _tok(s)
            if st and st <= (job_skills | doc_text):
                have.append(s)
            else:
                missing.append(s)
        cov = len(have) / len(prefs.must_have_skills) if prefs.must_have_skills else 1.0
    else:
        cov = 1.0
    s_skills = w["must_have_skills"] * cov

    # ---- skills: nice to have
    if prefs.nice_to_have_skills:
        n_hit = sum(1 for s in prefs.nice_to_have_skills
                    if _tok(s) and _tok(s) <= (job_skills | doc_text))
        nice_cov = n_hit / len(prefs.nice_to_have_skills)
        s_nice = w["nice_skills"] * nice_cov
        if n_hit:
            got = [s for s in prefs.nice_to_have_skills
                   if _tok(s) and _tok(s) <= (job_skills | doc_text)]
            reasons.append(f"nice-to-haves present: {', '.join(got[:3])}")
    else:
        s_nice = w["nice_skills"] * 1.0 if prefs.must_have_skills else 0.0

    # ---- role/title
    if prefs.role:
        rt = _tok(prefs.role)
        tt = _tok(job.title)
        inter = rt & tt
        title_cov = len(inter) / len(rt) if rt else 0.0
        # partial credit: role words found in description
        if title_cov < 1.0:
            in_desc = rt & doc_text
            title_cov = max(title_cov, 0.5 * len(in_desc) / len(rt) if rt else 0.0)
        s_title = w["title_match"] * title_cov
        if title_cov >= 0.6:
            reasons.append(f"role matches '{prefs.role}'")
        elif title_cov >= 0.3:
            warnings.append(f"partial role match for '{prefs.role}'")
    else:
        s_title = w["title_match"] * 0.5   # neutral when no role known

    # ---- seniority
    level_words = {
        "junior": {"junior", "entry", "graduate", "i", "associate"},
        "mid": {"mid", "ii", "intermediate"},
        "senior": {"senior", "iii", "sr"},
        "lead": {"lead", "principal", "staff", "iv", "head", "chief"},
    }
    if prefs.seniority:
        want = prefs.seniority
        jt = _tok(job.title)
        lvl_found = None
        for lvl, words in level_words.items():
            if jt & words:
                lvl_found = lvl
                break
        if lvl_found == want:
            s_sen = w["seniority"]
            reasons.append(f"seniority {want} matches")
        elif lvl_found is None:
            s_sen = w["seniority"] * 0.6   # unstated level: partial
        else:
            order = ["junior", "mid", "senior", "lead"]
            d = abs(order.index(lvl_found) - order.index(want))
            s_sen = w["seniority"] * max(0.0, 0.5 - 0.2 * d)
            warnings.append(f"posted level looks {lvl_found}, you want {want}")
    else:
        s_sen = w["seniority"] * 0.6

    # ---- location
    if prefs.locations:
        jloc = _tok(job.location)
        # allow "Bengaluru" ~ "Bangalore" style prefixes: match first token
        hit = any(_tok(loc) and (_tok(loc) <= jloc or _tok(loc) & jloc)
                  for loc in prefs.locations)
        remote_ok = "remote" in _tok(job.location) or "remote" in _tok(job.work_type)
        if hit:
            s_loc = w["location"]
            reasons.append(f"location {job.location.split(',')[0]} matches")
        elif remote_ok and any("remote" in _tok(l) or True for l in prefs.locations):
            # treat remote jobs as location-neutral (see README caveat)
            s_loc = w["location"] * 0.7
            warnings.append("location unknown/remote - partial credit")
        else:
            s_loc = 0.0
            warnings.append(f"outside your locations ({', '.join(prefs.locations)})")
    else:
        s_loc = w["location"] * 0.6

    raw = s_skills + s_nice + s_title + s_sen + s_loc

    # ---- dealbreakers: hard cap + warning, never silently
    for db in prefs.dealbreakers or []:
        dbt = _tok(db)
        blob = _tok(job.title + " " + " ".join(job.skills) + " " + job.location)
        if dbt and dbt <= blob:
            raw = min(raw, 0.15)
            warnings.append(f"DEALBREAKER: {db}")
        elif db.startswith("no remote") and "remote" not in blob:
            raw = min(raw, 0.15)
            warnings.append(f"DEALBREAKER: {db}")
        elif db.startswith("remote work") and "remote" in blob:
            raw = min(raw, 0.15)
            warnings.append(f"DEALBREAKER: {db}")
        elif db.startswith("location:") and db[9:].strip():
            loc = _tok(db[9:])
            if loc and loc <= jloc_full(job):
                raw = min(raw, 0.15)
                warnings.append(f"DEALBREAKER: {db}")
        elif db.startswith("role:") and db[5:].strip():
            r = _tok(db[5:])
            if r and r <= _tok(job.title):
                raw = min(raw, 0.15)
                warnings.append(f"DEALBREAKER: {db}")

    if missing:
        warnings.append(f"missing must-haves: {', '.join(missing[:4])}")
    if have:
        reasons.append(f"must-have skills present: {', '.join(have[:3])}"
                        + (f" (+{len(have) - 3})" if len(have) > 3 else ""))
    if prefs.min_salary:
        # postings without salary fields: neutral note, no score change
        m = re.search(r"\$?\s*(\d{2,3})k?\s*(?:-|to|–)?\s*(\d{2,3})?k?\s*(?:/year| annually)?",
                      job.description, re.I)
        if m and m.group(1):
            posted = int(m.group(1)) * 1000
            if posted and posted < prefs.min_salary:
                warnings.append(f"salary ${posted:,} below your floor ${prefs.min_salary:,}")
                raw = min(raw, 0.45)
    if not reasons and not warnings:
        reasons.append("keyword-level match (no strong signals either way)")

    fit = max(0.0, min(1.0, raw))
    return MatchReport(
        job_id=job.job_id, title=job.title, company=job.company,
        location=job.location, fit_score=round(fit, 3),
        reasons=reasons[:4], warnings=warnings[:4], skills=job.skills[:8],
    )


def jloc_full(job: Job) -> set[str]:
    return _tok(job.location)


def rank(prefs: Preferences, jobs: list[Job], limit: int = 10) -> list[MatchReport]:
    reps = [score_job(prefs, j) for j in jobs]
    reps.sort(key=lambda r: -r.fit_score)
    return reps[:limit]
