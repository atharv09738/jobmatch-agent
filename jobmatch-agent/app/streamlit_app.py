"""Streamlit chat UI. Run: streamlit run app/streamlit_app.py

Kept dependency-light: st.chat_input + st.chat_message; no session_state
 gymnastics beyond one agent instance per user.
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jobagent.agent import JobAgent  # noqa: E402

st.set_page_config(page_title="Job-Match Agent", layout="centered")
st.title("💬 Job-Match Agent")
st.caption("Conversational agent over the shared postings dataset. "
           "Preferences persist; every match is a validated MatchReport.")

user = st.sidebar.text_input("User", "demo_user")

if "agent" not in st.session_state or st.session_state.get("user") != user:
    st.session_state.agent = JobAgent(user=user)
    st.session_state.user = user

agent: JobAgent = st.session_state.agent

if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "agent",
                                  "content": agent._greet()}]

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.write(m["content"])

prompt = st.chat_input("Tell me what you're looking for...")
if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.write(prompt)
    out = agent.chat(prompt)
    st.session_state.messages.append({"role": "agent", "content": out["reply"]})
    with st.chat_message("agent"):
        st.write(out["reply"])
        st.caption(f"intent={out['intent']} · tools={','.join(out['tool_calls']) or '-'} "
                   f"· {out['ms']}ms · backend={out['backend']}")
