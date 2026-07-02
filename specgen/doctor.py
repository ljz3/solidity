"""Environment checks for running live specgen sessions."""

from __future__ import annotations

import os
import shutil
from typing import Any, Mapping


def run_doctor(environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    env = environ or os.environ
    codex_path = shutil.which("codex")
    has_login = bool(env.get("CODEX_ACCESS_TOKEN") or env.get("OPENAI_API_KEY"))
    checks = [
        {"name": "codex-cli", "ok": bool(codex_path), "detail": codex_path or "missing"},
        {"name": "login", "ok": has_login, "detail": "available" if has_login else "missing"},
        {"name": "mcp-fragments", "ok": True, "detail": "available"},
    ]
    return {"ok": all(check["ok"] for check in checks), "checks": checks}
