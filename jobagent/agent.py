"""The agent loop: classify intent -> call tool(s) -> render reply.

Flow for a user turn:
  1. parse slots from the message (intent.py)
  2. merge slots into working prefs (remember-as-you-talk)
  3. decide the intent:
       search/get_job  -> call the matching tool
       remember         -> update prefs via tool, confirm
       summary          -> render stored prefs
       help             -> show help
       chitchat         -> skip tools
  4. compose the reply: tool summary + (optional) LLM-polished sentence

Every turn returns an AgentTurn dict with the full audit trail (messages,
tool log) - that's the trace P3's eval harness will score.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

from .config import settings
from .intent import parse, rule_parse
from .schema import ChatMessage, Preferences, MatchReport
from .tools import Tools, ToolResult


class JobAgent:
    def __init__(self, user: str = "default", tools: Tools | None = None,
                 backend=None, memory=None):
        self.user = user
        self.tools = tools or Tools(user=user, backend=backend, memory=memory)
        self.history: list[ChatMessage] = []
        self.n_turns = 0
        self.backend_name = self.tools.backend.name

    # ---------------------------------------------------------------- api
    def chat(self, text: str) -> dict:
        t0 = time.time()
        self.n_turns += 1
        slots = parse(text, self.tools.prefs)
        working = self.tools.prefs

        reply, intent, calls = self._handle(text, slots)
        ms = (time.time() - t0) * 1000

        self.history.append(ChatMessage(role="user", content=text,
                                        ts=time.time()))
        self.history.append(ChatMessage(role="agent", content=reply,
                                        tool_name=calls[-1] if calls else None,
                                        data={"intent": intent, "slots": slots},
                                        ts=time.time()))
        return {
            "user": self.user,
            "turn": self.n_turns,
            "intent": intent,
            "slots": slots,
            "reply": reply,
            "tool_calls": calls,
            "ms": round(ms, 1),
            "backend": self.backend_name,
        }

    # ---------------------------------------------------------------- core
    def _handle(self, text: str, slots: dict) -> tuple[str, str, list[str]]:
        low = text.lower().strip()
        prefs = self.tools.prefs

        # --- trivial intents first
        if low in {"hi", "hello", "hey", "yo"} or \
           (len(low) < 15 and low.rstrip("!.").endswith(("?", "morning", "evening"))):
            return self._greet(), "chitchat", []
        if low in {"help", "?", "/help"}:
            return self._help(), "help", []
        if low.startswith(("who am i", "what do i", "what do you know",
                           "my preferences", "summary", "recall")):
            return self._summary(prefs), "summary", []

        # --- slot updates: any parse hits become remembered preferences.
        # dealbreakers MERGE (a new dislike adds to the list), other slots
        # overwrite.
        if slots:
            if "dealbreakers" in slots and prefs.dealbreakers:
                merged_db = list(dict.fromkeys(
                    prefs.dealbreakers + slots["dealbreakers"]))
                slots = {**slots, "dealbreakers": merged_db}
            res = self.tools.call("remember", patch=slots)
            prefs = self.tools.prefs

        # --- get_job by id: "show job 5", "#5", "details for 82231".
        # Require an id-ish token (digits or 4+ chars) after the keyword so
        # "no finance jobs please" (id 's') never matches.
        import re
        m = re.search(r"\b(?:job|listing|posting|details?(?:\s+for|\s+of)?)\s*#?(\d+|[a-z]{4,})\b",
                      low)
        if not m:
            m = re.search(r"^#(\d+)\b", low)
        if m and not low.startswith(("forget", "remove", "drop")):
            res = self.tools.call("get_job", job_id=m.group(1))
            if res.ok:
                return self._render_report(res.data), "get_job", ["get_job"]
            return f"Couldn't find that job ({res.summary}).", "get_job", ["get_job"]

        # --- forget a preference
        if low.startswith(("forget", "remove", "drop")):
            return self._forget(text), "forget", []

        # --- otherwise: it's a search or a preference statement
        # a message with role/skills but no search verb: treat as prefs + light search
        is_search = low.startswith((
            "search", "find", "show", "look for", "looking for", "any", "get me",
            "what about", "jobs", "match", "recommend", "suggest"))
        wants_search = is_search or ("role" in slots or "must_have_skills" in slots)

        if wants_search:
            query = self._build_query(prefs, text)
            res = self.tools.call("search_jobs", query=query, k=5)
            if res.ok and res.data and res.data.matches:
                body = self._render_matches(res.data)
                note = self._llm_polish(text, res.data)
                return (body + ("\n\n" + note if note else "")), "search", ["search_jobs"]
            if res.ok:
                return (f"No matches yet. Tell me more: role, must-have skills, "
                        f"locations, seniority, dealbreakers.\n"), "search", ["search_jobs"]

        # pure preference statement with no search intent
        if slots:
            return (f"Noted: {self._fmt_slots(slots)}. "
                    f"Say 'search' when you want matches."), "remember", ["remember"]

        return (f"I help you find jobs. Tell me what you're looking for - role, "
                f"skills, location - or type 'help'."), "chitchat", []

    # ------------------------------------------------------------ helpers
    def _build_query(self, prefs: Preferences, text: str) -> str:
        q = text
        for lead in ("search", "find", "show me", "show", "look for", "looking for",
                     "get me", "any", "recommend", "suggest", "jobs for"):
            if q.lower().startswith(lead):
                q = q[len(lead):].strip(" .,")
                break
        if prefs.role and prefs.role not in q.lower():
            q = f"{prefs.role} {q}"
        return q.strip() or prefs.role or "jobs"

    def _greet(self) -> str:
        known = self.tools.prefs.role or self.tools.prefs.locations
        if known:
            return (f"Welcome back! Last time you were after "
                    f"{self.tools.prefs.role or 'a role'} "
                    f"{'in ' + ', '.join(self.tools.prefs.locations) if self.tools.prefs.locations else ''}"
                    f". Search again?").replace("  ", " ")
        return ("Hi! I'm your job-match agent. What role are you after? "
                "You can also add must-have skills, locations, seniority, "
                "dealbreakers - or type 'help'.")

    def _help(self) -> str:
        return (
            "I can do three things:\n"
            "  - search: 'find senior python roles in Bangalore with AWS'\n"
            "  - remember: 'I hate consulting' / 'must know Kubernetes' - stored per user\n"
            "  - show a job: 'show job 880123' or its id\n"
            "Preferences persist across restarts (data/user_memory.json)."
        )

    def _summary(self, prefs: Preferences) -> str:
        if not any([prefs.role, prefs.must_have_skills, prefs.locations,
                    prefs.seniority, prefs.dealbreakers]):
            return "You haven't told me anything yet - what role are you after?"
        lines = ["Here's what I have:"]
        if prefs.role: lines.append(f"  role: {prefs.role}")
        if prefs.must_have_skills:
            lines.append(f"  must-have skills: {', '.join(prefs.must_have_skills)}")
        if prefs.nice_to_have_skills:
            lines.append(f"  nice-to-have: {', '.join(prefs.nice_to_have_skills)}")
        if prefs.locations: lines.append(f"  locations: {', '.join(prefs.locations)}")
        if prefs.seniority: lines.append(f"  seniority: {prefs.seniority}")
        if prefs.work_type: lines.append(f"  work type: {prefs.work_type}")
        if prefs.min_salary: lines.append(f"  min salary: ${prefs.min_salary:,}")
        if prefs.dealbreakers: lines.append(f"  dealbreakers: {'; '.join(prefs.dealbreakers)}")
        return "\n".join(lines)

    def _forget(self, text: str) -> str:
        low = text.lower()
        prefs = self.tools.prefs
        # 'forget <field>' -> clear that field; 'forget everything' -> wipe
        targets = {
            "role": ["role", "job title", "title"],
            "locations": ["location", "locations", "city", "cities"],
            "must_have_skills": ["skill", "skills", "must-have", "must have"],
            "must-have skills": ["must-have skills"],
            "nice_to_have_skills": ["nice", "nice-to-have"],
            "dealbreakers": ["dealbreaker", "dealbreakers", "hate"],
            "seniority": ["seniority", "level"],
            "work_type": ["work type"],
            "min_salary": ["salary"],
        }
        if "everything" in low or "all" in low:
            self.tools.prefs = Preferences(user=self.user)
            self.tools.memory.set_prefs(self.tools.prefs)
            return "Cleared everything. Tell me what you're after."

        cleared = []
        for field_name, triggers in targets.items():
            if any(t in low for t in triggers):
                cur = getattr(prefs, field_name, None)
                if cur in (None, [], ""):
                    continue
                blank: dict = {field_name: None if field_name in
                               ("role", "seniority", "work_type", "min_salary")
                               else []}
                self.tools.prefs = prefs.update(**blank)
                self.tools.memory.set_prefs(self.tools.prefs)
                cleared.append(field_name.replace("_", " "))
                prefs = self.tools.prefs
        if cleared:
            return f"Forgot: {', '.join(cleared)}."
        return "Tell me what to forget: 'forget role' / 'forget dealbreakers' / 'forget everything'."

    def _fmt_slots(self, slots: dict) -> str:
        parts = []
        for k, v in slots.items():
            if isinstance(v, list):
                v = ", ".join(map(str, v))
            parts.append(f"{k}={v}")
        return "; ".join(parts)

    # ------------------------------------------------------------ render
    def _render_matches(self, resp) -> str:
        lines = [f"Top matches (of {len(resp.matches)}):"]
        for i, m in enumerate(resp.matches, 1):
            warn = f"  ! {'; '.join(m.warnings)}" if m.warnings else ""
            lines.append(
                f"{i}. [{m.fit_score:.2f}] {m.title} — {m.company} ({m.location})\n"
                f"     why: {'; '.join(m.reasons[:2])}"
                + (f"\n     ! {'; '.join(m.warnings[:2])}" if m.warnings else ""))
        return "\n".join(lines)

    def _render_report(self, rep: MatchReport) -> str:
        return (f"{rep.title} — {rep.company} ({rep.location})\n"
                f"fit: {rep.fit_score:.2f}\n"
                f"why: {'; '.join(rep.reasons)}\n"
                + (f"warnings: {'; '.join(rep.warnings)}" if rep.warnings else ""))

    # ------------------------------------------------------------ llm polish
    def _llm_polish(self, text: str, resp) -> str:
        """One-sentence LLM summary of the result set. Optional."""
        if not settings.use_llm:
            return ""
        try:
            import openai
            client = openai.OpenAI(api_key=settings.openai_api_key,
                                   base_url=settings.llm_base_url or None)
            top = resp.top_match
            prompt = (f"User asked: {text}\nTop matches: "
                      + "; ".join(f"{m.title}@{m.company} ({m.fit_score:.2f})"
                                  for m in resp.matches[:3])
                      + "\nWrite ONE short sentence (max 25 words) summarising these "
                        "matches for the user. No preamble.")
            r = client.chat.completions.create(
                model=settings.llm_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2, max_tokens=60,
            )
            return r.choices[0].message.content.strip()
        except Exception:
            return ""
