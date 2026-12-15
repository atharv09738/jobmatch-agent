"""Persistent per-user memory: Preferences (schema above) survive restarts.

Stored as JSON at data/user_memory.json. In production this would be a
feature store; JSON keeps the project honest and inspectable.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from .schema import Preferences
from .config import settings


class Memory:
    def __init__(self, path=None):
        self.path = path or settings.memory_path
        self.users: dict[str, dict] = {}
        self._load()

    # ------------------------------------------------------------- storage
    def _load(self):
        if self.path.exists():
            try:
                self.users = json.load(open(self.path))
            except json.JSONDecodeError:
                self.users = {}

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        json.dump(self.users, open(self.path, "w"), indent=2)

    # ------------------------------------------------------------- access
    def get_prefs(self, user: str) -> Preferences | None:
        rec = self.users.get(user)
        if not rec:
            return None
        try:
            return Preferences.model_validate(rec["prefs"])
        except Exception:
            return None

    def set_prefs(self, prefs: Preferences):
        """Upsert a user's preferences, with a small update history."""
        user = prefs.user
        old = self.users.get(user, {}).get("prefs", {})
        self.users.setdefault(user, {
            "created": datetime.now(timezone.utc).isoformat(),
        })
        self.users[user]["prefs"] = prefs.model_dump()
        self.users[user]["updated"] = datetime.now(timezone.utc).isoformat()
        changes = [k for k, v in prefs.model_dump().items()
                   if v != old.get(k) and v not in (None, [], "")]
        if changes:
            self.users[user].setdefault("history", []).append({
                "at": datetime.now(timezone.utc).isoformat(),
                "changed": changes,
            })
        self._save()

    def forget_user(self, user: str):
        self.users.pop(user, None)
        self._save()

    def known_users(self) -> list[str]:
        return sorted(self.users.keys())
