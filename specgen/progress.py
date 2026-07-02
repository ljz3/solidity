"""Human-facing progress formatting."""

from __future__ import annotations

import sys
from typing import Any, Iterable, Mapping, TextIO


class ProgressLogger:
    def __init__(self, *, quiet: bool = False, stream: TextIO | None = None) -> None:
        self.quiet = quiet
        self.stream = stream or sys.stderr

    def log(self, message: str) -> None:
        if not self.quiet:
            print(message, file=self.stream)

    def step(self, step_number: int, step_name: str, status: str = "started") -> None:
        self.log(f"[specgen] step {step_number}: {step_name} {status}")


def format_failure_summaries(manifest: Mapping[str, Any] | Iterable[Mapping[str, Any]]) -> str:
    if isinstance(manifest, Mapping):
        failures = manifest.get("failures", [])
    else:
        failures = list(manifest)
    lines = []
    for failure in failures:
        step = failure.get("step", "unknown")
        message = failure.get("message", "failed")
        resumable = "resumable" if failure.get("resumable", False) else "not resumable"
        lines.append(f"{step}: {message} ({resumable})")
    return "\n".join(lines)


def quiet_progress() -> ProgressLogger:
    return ProgressLogger(quiet=True)
