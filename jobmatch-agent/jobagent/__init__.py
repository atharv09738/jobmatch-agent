"""Conversational Job-Match Agent.

Package layout:
    config         - settings loaded from env / .env
    data           - loads the shared job-postings dataset (P2's raw input)
    schema         - Pydantic models: Preferences, MatchReport, structured output
    memory         - persistent per-user preferences (JSON)
    search_backend - search_jobs backend: the jobsearch engine (P2) if
                     importable, else a self-contained keyword fallback so the
                     agent runs anywhere with zero heavy deps.
    intent         - slot-filling intent parser (LLM-assisted, rule fallback)
    scoring        - deterministic fit scoring from preferences + posting text
    tools          - the three tools the agent can call
    agent          - the conversation loop / tool dispatch
"""
