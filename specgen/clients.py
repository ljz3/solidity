"""Codex CLI subprocess adapter.

The adapter is deliberately small and injectable so tests can use fake process
factories.  Specgen owns stdout, stderr, event parsing, and output-file reads;
Codex sessions are never asked to create run metadata themselves.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
from typing import Any, Callable, Mapping

from .errors import CodexCliError


def build_codex_exec_command(
    prompt_file: str | Path,
    output_file: str | Path | None = None,
    *,
    cwd: str | Path | None = None,
    repo_root: str | Path | None = None,
    state_path: str | Path | None = None,
    session_id: str | None = None,
    hook_policy_path: str | Path | None = None,
    enabled_tools: list[str] | None = None,
) -> list[str]:
    del prompt_file, output_file
    command = [
        "codex",
        "exec",
        "--sandbox",
        "read-only",
        "--json",
        "--dangerously-bypass-hook-trust",
        "--skip-git-repo-check",
    ]
    if cwd:
        command.extend(["--cd", str(cwd)])
    if repo_root and state_path and session_id:
        for override in _mcp_config_overrides(repo_root, state_path, session_id, hook_policy_path, enabled_tools or []):
            command.extend(["--config", override])
    command.append("-")
    return command


def codex_subprocess_env(environ: Mapping[str, str] | None = None) -> dict[str, str]:
    source = dict(environ or os.environ)
    scrubbed: dict[str, str] = {}
    for key, value in source.items():
        upper = key.upper()
        if ("API_KEY" in upper or upper.endswith("_TOKEN")) and key not in {"CODEX_ACCESS_TOKEN", "CODEX_API_KEY"}:
            continue
        scrubbed[key] = value
    return scrubbed


class CodexCliClient:
    def __init__(
        self,
        *,
        process_factory: Callable[..., Any] | None = None,
    ) -> None:
        self.process_factory = process_factory or subprocess.Popen

    def run(
        self,
        prompt: str,
        *,
        cwd: str | Path,
        transcript_dir: str | Path,
        purpose: str,
        repo_root: str | Path | None = None,
        state_path: str | Path | None = None,
        session_id: str | None = None,
        hook_policy_path: str | Path | None = None,
        enabled_tools: list[str] | None = None,
    ) -> dict[str, Any]:
        transcript_path = Path(transcript_dir)
        transcript_path.mkdir(parents=True, exist_ok=True)
        prompt_file = transcript_path / f"{purpose}-prompt.txt"
        prompt_file.write_text(prompt, encoding="utf-8")
        command = build_codex_exec_command(
            prompt_file,
            cwd=cwd,
            repo_root=repo_root,
            state_path=state_path,
            session_id=session_id,
            hook_policy_path=hook_policy_path,
            enabled_tools=enabled_tools,
        )
        process = self.process_factory(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(cwd),
            env=codex_subprocess_env(),
            text=True,
        )
        stdout, stderr = process.communicate(prompt)
        events = _parse_jsonl(stdout)
        if process.returncode != 0:
            raise CodexCliError("Codex CLI exited nonzero", returncode=process.returncode, stdout=stdout, stderr=stderr)
        return {"events": events, "stdout": stdout, "stderr": stderr, "command": command}


def _mcp_config_overrides(
    repo_root: str | Path,
    state_path: str | Path,
    session_id: str,
    hook_policy_path: str | Path | None,
    enabled_tools: list[str],
) -> list[str]:
    python = sys.executable or "python3"
    root_path = Path(repo_root).resolve()
    state = Path(state_path).resolve()
    args = ["-m", "specgen", "mcp-server", "--state", str(state), "--session-id", session_id]
    overrides = [
        f"mcp_servers.specgen.command={_toml_string(python)}",
        f"mcp_servers.specgen.args={_toml_array(args)}",
        f"mcp_servers.specgen.cwd={_toml_string(str(root_path))}",
        "mcp_servers.specgen.required=true",
        'mcp_servers.specgen.default_tools_approval_mode="approve"',
    ]
    if enabled_tools:
        overrides.append(f"mcp_servers.specgen.enabled_tools={_toml_array(enabled_tools)}")
    if hook_policy_path is not None:
        hook_command = " ".join(
            [
                f"PYTHONPATH={shlex.quote(str(root_path))}",
                shlex.quote(python),
                "-m",
                "specgen",
                "hook",
                "--policy",
                shlex.quote(str(Path(hook_policy_path).resolve())),
            ]
        )
        hook_value = (
            "[{ matcher = \"*\", hooks = [{ type = \"command\", command = "
            + _toml_string(hook_command)
            + ', timeout = 30, statusMessage = "Checking Specgen tool policy" }] }]'
        )
        overrides.append(f"hooks.PreToolUse={hook_value}")
    return overrides


def _toml_string(value: str) -> str:
    return json.dumps(value)


def _toml_array(values: list[str]) -> str:
    return "[" + ",".join(_toml_string(value) for value in values) + "]"


def _parse_jsonl(text: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def _parse_final_json(text: str) -> Any:
    stripped = text.strip()
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        fenced = _extract_fenced_json(stripped)
        if fenced is None:
            raise
        return json.loads(fenced)


def _extract_fenced_json(text: str) -> str | None:
    marker = "```"
    start = text.find(marker)
    while start != -1:
        content_start = text.find("\n", start + len(marker))
        if content_start == -1:
            return None
        info = text[start + len(marker) : content_start].strip().lower()
        end = text.find(marker, content_start + 1)
        if end == -1:
            return None
        if info in ("json", ""):
            return text[content_start + 1 : end].strip()
        start = text.find(marker, end + len(marker))
    return None
