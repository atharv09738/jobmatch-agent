"""Intent parser: user text -> (intent, slots).

Two interchangeable layers:
  LLM layer  - OpenAI-compatible chat completion, JSON-constrained prompt
               (used when settings.use_llm); retries once, then falls back
  Rule layer  - regex slot extraction; always available, deterministic,
               fully covered by tests
"""
from __future__ import annotations

import json
import re

from .schema import Preferences

INTENTS = ["search", "get_job", "remember", "forget", "summary", "help", "chitchat"]

# ------------------------------------------------------------------ rules

ROLE_HINTS = [
    "software engineer", "data scientist", "data engineer", "machine learning engineer",
    "ml engineer", "product manager", "project manager", "backend engineer",
    "frontend engineer", "full stack", "devops", "sre", "qa engineer",
    "business analyst", "business intelligence", "analytics", "nurse",
    "accountant", "designer", "ux designer", "recruiter", "sales",
    "marketing", "java developer", "python developer", "web developer",
]

# "junior data scientist" etc.; queries starting with a search verb are
# queries, not role statements
SKILL_HINTS = [
    "python", "sql", "aws", "docker", "kubernetes", "react", "typescript",
    "javascript", "spark", "airflow", "kafka", "dbt", "snowflake", "tableau",
    "machine learning", "pytorch", "postgresql", "css", "figma",
    "next.js", "a/b testing",
]

# "no/on-site" etc. -> dealbreaker phrasing
DEALBREAKERS = {
    r"\bno (?:remote|wfh|work from home)\b": "remote work",
    r"\bmust be (?:remote|remote-only)\b": "no remote",
    r"\bnot (?:in|around) ([a-z ]+?)\s*(?:$|[,.;])": "location:{g}",
    r"\bno ([a-z+#. ]{2,20}?) (?:jobs|roles|positions)\b": "{g}",
    # "I hate X and Y", "nothing X", "I don't want Z": capture the list
    r"\b(?:i (?:hate|dislike|avoid|don'?t want|do not want)|nothing)\s+"
    r"([a-z+#. ]{2,40}?)(?:\s+(?:roles?|jobs?|positions?|work|companies?)|$|[,.;])": "{list}",
}

NICE_TO_HAVE = re.compile(
    r"\b(?:nice to have|prefer(?:ably)?|bonus(?:es)?|familiar(?:ity)? with|"
    r"plus(?:es)? if|would like|'?d love|love|enjoy|also (?:want|like))\s+"
    r"(?:is\s+|are\s+|to\s+)?(.+?)(?:$|[,.;])", re.I)

SENIORITY_RE = re.compile(
    r"\b(junior|entry[- ]level|graduate|mid(?:-level)?|senior|lead|principal|"
    r"head of|chief)\b", re.I)
SENIORITY_MAP = {
    "junior": "junior", "entry-level": "junior", "entry level": "junior",
    "graduate": "junior", "mid": "mid", "mid-level": "mid",
    "senior": "senior", "lead": "lead", "principal": "lead",
    "head of": "lead", "chief": "lead",
}

WORK_TYPES = ["full-time", "full time", "part-time", "part time",
              "contract", "internship"]
LOC_RE = re.compile(r"\b(?:in|near|around|based in|at)\s+([A-Z][a-zA-Z .'-]+?)(?:$|[,.;](?!\d)|\s+(?:with|and|where|that|role|job))", re.I)
# "min salary 50000", "at least 80k", "above 70,000"
SALARY_RE = re.compile(
    r"(?:at least|minimum|at minimum|min(?:imum)?(?: of)?|above|over|no less than)\s*"
    r"(?:[$€£]?\s*)(\d{2,3})\s*k?\b|(?:[$€£])\s*(\d{4,6})\b", re.I)


def _after(text: str, marker: str) -> str | None:
    idx = text.find(marker)
    if idx == -1:
        return None
    return text[idx + len(marker):].strip(" .!") or None


def rule_parse(text: str, existing: Preferences | None) -> dict:
    """Extract slots with regexes. Returns a dict of found values only."""
    t = " " + text.strip() + " "
    low = t.lower()
    slots: dict = {}

    # messages that start with a search verb are queries, not role statements
    is_query = low.lstrip().startswith((
        "search", "find", "show", "look for", "looking for", "get me",
        "recommend", "suggest", "any ", "match", "jobs"))

    # role: longest matching hint phrase in the text
    role = None
    for h in sorted(ROLE_HINTS, key=len, reverse=True):
        if h in low:
            role = h
            break
    if role is None and not is_query:
        m = re.search(r"\b(?:i(?:'m| am)? ?(?:am|looking for|want|need|searching for)|"
                      r"looking for|find|show|search)\s+(?:a |an |some )?"
                      r"((?:[a-z+#.]+ ){0,3}[a-z+#.]+?)\s*(?:jobs?|roles?|positions?|work)?"
                      r"(?:$|[,.;]|\s+(?:with|in|at|that|where|and))", low)
        if m and m.group(1).strip():
            role = m.group(1).strip()
    if role:
        slots["role"] = role

    # skills mentioned as "<skill> roles/jobs/engineers" in a query:
    # "junior python roles in Bengaluru" -> must_have: python
    if is_query or role:
        skill_hits = []
        for sk in SKILL_HINTS:
            if re.search(rf"\b{re.escape(sk)}\s+(?:roles?|jobs?|positions?|"
                         r"engineers?|developers?|analysts?|scientists?)\b", low):
                skill_hits.append(sk)
        if skill_hits:
            slots["must_have_skills"] = list(
                dict.fromkeys(slots.get("must_have_skills", []) + skill_hits))

    # skills: explicit lists after with/must know/experience in
    skills: list[str] = []
    for m in re.finditer(
            r"\b(?:with|must (?:know|have)|know(?:ing)?|experienced? in|"
            r"skilled in|strong (?:in|with)|good at|requires?)\s+"
            r"(.+?)(?:$|[,.;])", low):
        chunk = m.group(1)
        for part in re.split(r"\band\b|,|;|\bor\b", chunk):
            p = part.strip(" .")
            # cut trailing non-skill words: locations, work types, qualifiers
            p = re.split(r"\b(?:in|near|around|based in|remote|full[- ]time|"
                         r"part[- ]time|only)\b", p)[0].strip(" .")
            p = re.sub(r"^(?:\d+\+?\s*)?(?:years?|yrs?)\b.*$", "", p).strip()
            if 2 <= len(p) <= 30 and p not in {"experience", "a", "the"}:
                skills.append(p)
    if skills:
        slots["must_have_skills"] = skills[:8]

    # nice to have
    m = NICE_TO_HAVE.search(low)
    if m and m.group(1):
        nice = [p.strip() for p in re.split(r"\band\b|,", m.group(1))
                if 2 <= len(p.strip()) <= 30]
        if nice:
            slots["nice_to_have_skills"] = nice[:6]

    # seniority
    m = SENIORITY_RE.search(low)
    if m:
        s = SENIORITY_MAP.get(m.group(1).lower().replace(" ", "-")) \
            or SENIORITY_MAP.get(m.group(1).lower())
        if s:
            slots["seniority"] = s

    # work type
    for w in WORK_TYPES:
        if w in low:
            slots["work_type"] = w.replace(" ", "-")
            break

    # locations
    locs: list[str] = []
    for m in LOC_RE.finditer(t):
        g = m.group(1).strip(" .,")
        if g and g.lower() not in {"a", "the", "me"} and len(g) <= 30:
            locs.append(g)
    if locs:
        slots["locations"] = locs[:4]

    # min salary
    m = SALARY_RE.search(low)
    if m:
        g = m.group(1) or m.group(2)
        if g:
            v = int(g.replace(",", ""))
            slots["min_salary"] = v * 1000 if v < 1000 else v

    return slots


def rule_dealbreakers(text: str) -> list[str]:
    low = " " + text.lower() + " "
    out: list[str] = []
    for pat, tmpl in DEALBREAKERS.items():
        for m in re.finditer(pat, low):
            g = (m.group(1) or "").strip() if m.groups() else ""
            if tmpl == "{list}":
                # split the captured list on and/or/comma -> one dealbreaker each
                for part in re.split(r"\s+(?:and|or)\s+|,\s*", g):
                    p = part.strip()
                    # drop trailing non-object words
                    p = re.split(r"\s+(?:roles?|jobs?|positions?|stuff|things)\b", p)[0].strip()
                    if 2 <= len(p) <= 30:
                        out.append(p)
            else:
                out.append(tmpl.format(g=g) if "{g}" in tmpl else tmpl)
    return out


# ------------------------------------------------------------------ LLM

PROMPT = """You extract job-search preferences from a user message.
Return ONLY a JSON object, no prose, with any of these keys that are present
in the message (omit missing ones):
  role (string), must_have_skills (list[str]), nice_to_have_skills (list[str]),
  dealbreakers (list[str]), locations (list[str]), seniority (one of junior|mid|senior|lead),
  work_type (one of full-time|part-time|contract|internship), min_salary (int)
User message: {text}"""


def llm_parse(text: str) -> dict | None:
    """JSON-slot extraction via OpenAI-compatible API. None on failure."""
    if not _client():
        return None
    try:
        rsp = _client().chat.completions.create(
            model=settings.llm_model,
            messages=[{"role": "user", "content": PROMPT.format(text=text)}],
            temperature=0.0,
            response_format={"type": "json_object"},
        )
        raw = rsp.choices[0].message.content or ""
        return json.loads(re.sub(r"^```(json)?|```$", "", raw.strip()))
    except Exception:
        return None


# ------------------------------------------------------------------ api

from .config import settings as _settings_mod  # noqa: E402


def _client():
    openai = _settings_mod
    if openai is None:
        return None
    try:
        import openai as _openai
        key = _settings_mod.openai_api_key
        if not key:
            return None
        kwargs = {"api_key": key}
        if _settings_mod.llm_base_url:
            kwargs["base_url"] = _settings_mod.llm_base_url
        return _openai.OpenAI(**kwargs)
    except Exception:
        return None


def parse(text: str, existing: Preferences | None = None,
          use_llm: bool | None = None) -> dict:
    """Best-effort slot extraction: LLM if enabled, else rules."""
    slots: dict = {}
    db: list[str] = []
    if use_llm if use_llm is not None else _settings_mod.use_llm:
        got = llm_parse(text)
        if isinstance(got, dict):
            slots.update({k: v for k, v in got.items()
                          if k in {"role", "must_have_skills", "nice_to_have_skills",
                                   "locations", "seniority", "work_type", "min_salary"}
                          and v not in (None, "", [])})
            if isinstance(got.get("dealbreakers"), list):
                db = [str(x) for x in got["dealbreakers"]][:6]
    if not slots:
        slots = rule_parse(text, existing)
    if not db:
        db = rule_dealbreakers(text)
    if db:
        slots["dealbreakers"] = db
    return slots
