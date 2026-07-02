"""Command line interface for specgen."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

if __package__ in (None, ""):  # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "specgen"

from .doctor import run_doctor
from .errors import SpecgenError
from .hooks import run_hook
from .mcp import run_stdio
from .pipeline import resume_run, run_new
from .progress import ProgressLogger, format_failure_summaries
from .runtime import format_usage_summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="specgen")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quiet", action="store_true")
    mode.add_argument("--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command")
    run = sub.add_parser("run")
    run.add_argument("--repo-root", default=".")
    run.add_argument("--doc", action="append", dest="docs")
    run.add_argument("--run-id")
    resume = sub.add_parser("resume")
    resume.add_argument("run_dir")
    sub.add_parser("doctor")
    mcp = sub.add_parser("mcp-server")
    mcp.add_argument("--state", required=True)
    mcp.add_argument("--session-id", required=True)
    hook = sub.add_parser("hook")
    hook.add_argument("--policy", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    progress = ProgressLogger(quiet=args.quiet)
    try:
        command = args.command or "run"
        if command == "doctor":
            result = run_doctor()
            for check in result["checks"]:
                progress.log(f"{check['name']}: {'ok' if check['ok'] else 'missing'}")
            return 0 if result["ok"] else 1
        if command == "mcp-server":
            return run_stdio(["--state", args.state, "--session-id", args.session_id])
        if command == "hook":
            return run_hook(["--policy", args.policy])
        if command == "resume":
            result = resume_run(args.run_dir, progress=progress)
            print(result["run_dir"])
            return 0
        result = run_new(Path(args.repo_root), doc_patterns=args.docs, run_id=args.run_id, progress=progress)
        print(result["run_dir"])
        progress.log(format_usage_summary(result["usage"]))
        return 0
    except SpecgenError as exc:
        print(format_failure_summaries([{"step": "specgen", "message": exc.message, "resumable": True}]), file=sys.stderr)
        return 1
    except Exception as exc:
        print(format_failure_summaries([{"step": "specgen", "message": str(exc), "resumable": True}]), file=sys.stderr)
        return 1


specgen_main = main


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
