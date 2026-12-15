"""Scripted demo: a full conversation, plus a restart to prove persistence.

Produces demo_transcript.json (consumed by README + P3's eval harness).
Run: python scripts/run_demo.py [--user demo_user]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jobagent.agent import JobAgent  # noqa: E402

SCRIPT = [
    # preference statements (remember-as-you-talk)
    "Hi",
    "I'm a junior data scientist looking for my first proper role",
    "I must know Python and SQL, and I'd love machine learning or A/B testing",
    "I'm based in Bengaluru, and I want full-time only",
    "I hate consulting and finance roles",
    # search using accumulated preferences
    "search for me",
    # refine: dealbreaker in action
    "no finance jobs please",
    "search",
    # job details by id
    "show job 880003",
    # summary
    "what do you know about me",
    # forget
    "forget dealbreakers",
    "what do you know about me",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="demo_user")
    ap.add_argument("--out", default=str(ROOT / "data" / "demo_transcript.json"))
    args = ap.parse_args()

    # pass 1: full conversation
    agent = JobAgent(user=args.user)
    turns = []
    print("=" * 70)
    for line in SCRIPT:
        out = agent.chat(line)
        turns.append(out)
        print(f"you>    {line}")
        print(f"agent>  {out['reply']}")
        print(f"       [{out['intent']} | {out['ms']}ms | tools: "
              f"{','.join(out['tool_calls']) or '-'} | backend {out['backend']}]")
        print("-" * 70)

    # pass 2: restart -> new agent, same user; prefs must survive
    agent2 = JobAgent(user=args.user)
    out = agent2.chat("who am i")
    print("RESTART (new process, same user):", out["reply"])
    restart_ok = "data scientist" in out["reply"].lower()
    print(f"persistence across restart: {'OK' if restart_ok else 'FAILED'}")

    doc = {
        "user": args.user,
        "backend": turns[0]["backend"] if turns else None,
        "turns": turns,
        "restart_test": {"query": "who am i", "reply": out["reply"],
                         "persisted": restart_ok},
        "tool_call_log": [c.model_dump() for c in agent.tools.call_log],
    }
    outp = Path(args.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    json.dump(doc, open(outp, "w"), indent=2)
    print(f"\nwrote {outp}")
    return 0 if restart_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
