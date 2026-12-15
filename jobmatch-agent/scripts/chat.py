"""Interactive CLI chat. Run: python scripts/chat.py [--user name]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jobagent.agent import JobAgent  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="demo_user")
    args = ap.parse_args()

    agent = JobAgent(user=args.user)
    print(f"job-agent CLI (user={args.user}, backend={agent.backend_name}). "
          "Type 'exit' to quit, 'help' for usage.\n")
    while True:
        try:
            line = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line.lower() in {"exit", "quit"}:
            break
        out = agent.chat(line)
        print(f"agent> {out['reply']}\n")
        print(f"      [{out['intent']} | {out['ms']}ms | tools: "
              f"{','.join(out['tool_calls']) or '-'}]\n")


if __name__ == "__main__":
    main()
