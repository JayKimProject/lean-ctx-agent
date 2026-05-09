"""
Lean-Ctx Code Agent
====================
A Claude-powered code agent that routes all file reads and shell calls
through lean-ctx — a context runtime that compresses output before it
hits the model (60-95% token reduction, ~13 tokens per cached re-read).

lean-ctx must be running as an HTTP server before you start the agent:

    lean-ctx serve --project-root /path/to/project

Install lean-ctx:
    curl -fsSL https://leanctx.com/install.sh | sh
    # or: brew install lean-ctx | npm i -g lean-ctx | cargo install lean-ctx

Usage:
    python main.py --project . --task "add type hints to all functions"
    python main.py --project ./my-app --task "write tests for the auth module"
    python main.py --project . --task "find and fix the memory leak" --quiet
    python main.py --project . --task "refactor utils.py" --ctx-url http://127.0.0.1:9000
"""

import argparse
import os
import sys

import anthropic
from dotenv import load_dotenv

from agent import LeanCtxAgent

load_dotenv()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="lean-ctx-powered Claude code agent.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--project",
        default=".",
        metavar="PATH",
        help="Project root directory (default: current directory).",
    )
    parser.add_argument(
        "--task",
        required=True,
        help="Coding task for the agent to complete.",
    )
    parser.add_argument(
        "--ctx-url",
        default="http://127.0.0.1:8080",
        metavar="URL",
        help="lean-ctx HTTP server URL (default: http://127.0.0.1:8080).",
    )
    parser.add_argument(
        "--ctx-token",
        default="",
        metavar="TOKEN",
        help="Bearer token for lean-ctx server (if auth is enabled).",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress tool call logs; print only the final result.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: ANTHROPIC_API_KEY not set.")
        print("       Copy .env.example → .env and add your key, or export it in the shell.")
        sys.exit(1)

    ctx_token = args.ctx_token or os.getenv("LEANCTX_BEARER_TOKEN", "")

    client = anthropic.Anthropic(api_key=api_key)
    agent = LeanCtxAgent(
        project_root=args.project,
        client=client,
        lean_ctx_url=args.ctx_url,
        lean_ctx_token=ctx_token,
        verbose=not args.quiet,
    )

    result = agent.run(task=args.task)

    print("\n" + "╔" + "═" * 70 + "╗")
    print("║" + "  RESULT".center(70) + "║")
    print("╚" + "═" * 70 + "╝\n")
    print(result)
    print("\n" + "─" * 72)


if __name__ == "__main__":
    main()
