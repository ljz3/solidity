"""PreToolUse hook policy for raw documentation and runtime data reads."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import sys
from typing import Any, Iterable, Mapping


@dataclass(frozen=True)
class HookDecision:
    allowed: bool
    message: str = ""
    reason: str = ""


class HookPolicy:
    def __init__(
        self,
        repo_root: str | Path,
        selected_doc_paths: Iterable[str],
        *,
        run_id: str | None = None,
        allowed_mcp_server: str = "specgen",
    ) -> None:
        self.repo_root = Path(repo_root).resolve()
        self.doc_paths = {self._resolve(path) for path in selected_doc_paths}
        self.run_root = (self.repo_root / "specgen-data" / "runs" / run_id).resolve() if run_id else None
        self.allowed_mcp_server = allowed_mcp_server

    def evaluate(self, event: Mapping[str, Any] | str | Path) -> HookDecision:
        if isinstance(event, Mapping):
            tool_name = _tool_name(event)
            if tool_name and not _is_allowed_specgen_tool(tool_name, self.allowed_mcp_server):
                return HookDecision(False, _NON_SPECGEN_MESSAGE, "non-specgen-tool")
        path = self._path_from_event(event)
        if path is None:
            return HookDecision(True)
        resolved = path.resolve()
        if resolved in self.doc_paths:
            return HookDecision(False, _STEERING_MESSAGE, "raw-doc-read")
        if self.run_root and _is_relative_to(resolved, self.run_root):
            return HookDecision(False, _STEERING_MESSAGE, "runtime-data-read")
        return HookDecision(True)

    def response_for(self, event: Mapping[str, Any] | str | Path) -> dict[str, Any]:
        decision = self.evaluate(event)
        permission = "allow" if decision.allowed else "deny"
        payload: dict[str, Any] = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": permission,
            },
            "allowed": decision.allowed,
        }
        if decision.message:
            payload["hookSpecificOutput"]["permissionDecisionReason"] = decision.message
            payload["message"] = decision.message
        if decision.reason:
            payload["reason"] = decision.reason
        return payload

    def to_json(self) -> dict[str, Any]:
        return {
            "repo_root": str(self.repo_root),
            "selected_doc_paths": sorted(path.relative_to(self.repo_root).as_posix() for path in self.doc_paths),
            "run_id": self.run_root.name if self.run_root else None,
            "allowed_mcp_server": self.allowed_mcp_server,
        }

    @classmethod
    def from_json(cls, value: Mapping[str, Any]) -> "HookPolicy":
        return cls(
            value["repo_root"],
            value.get("selected_doc_paths", []),
            run_id=value.get("run_id"),
            allowed_mcp_server=value.get("allowed_mcp_server", "specgen"),
        )

    def _resolve(self, path: str | Path) -> Path:
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = self.repo_root / candidate
        return candidate.resolve()

    def _path_from_event(self, event: Mapping[str, Any] | str | Path) -> Path | None:
        if isinstance(event, (str, Path)):
            return self._resolve(event)
        for key in ("path", "file_path", "target", "argument"):
            value = event.get(key)
            if isinstance(value, str) and value:
                return self._resolve(value)
        args = event.get("tool_input") or event.get("input")
        if isinstance(args, Mapping):
            return self._path_from_event(args)
        return None


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


_STEERING_MESSAGE = (
    "Direct reads of selected Solidity documentation and specgen runtime data are blocked. "
    "Use MCP-approved fragments through fragment.list and fragment.read instead."
)
_NON_SPECGEN_MESSAGE = "Only Specgen MCP tools on the stable specgen server are allowed during this session."


def _tool_name(event: Mapping[str, Any]) -> str | None:
    for key in ("tool_name", "toolName", "tool", "name"):
        value = event.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def _is_allowed_specgen_tool(tool_name: str, server_name: str) -> bool:
    if tool_name.startswith(f"mcp__{server_name}__"):
        return True
    return tool_name in {
        "session.context",
        "fragment.list",
        "fragment.read",
        "category.create",
        "category.assign_fragments",
        "artifact.submit",
        "artifact.get",
    }


def write_hook_policy(path: str | Path, policy: HookPolicy) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(policy.to_json(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


def run_hook(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="specgen hook")
    parser.add_argument("--policy", required=True)
    args = parser.parse_args(argv)
    policy = HookPolicy.from_json(json.loads(Path(args.policy).read_text(encoding="utf-8")))
    raw = sys.stdin.read() or "{}"
    try:
        event = json.loads(raw)
    except json.JSONDecodeError:
        event = {}
    if not isinstance(event, Mapping):
        event = {}
    response = policy.response_for(event)
    sys.stdout.write(json.dumps({"hookSpecificOutput": response["hookSpecificOutput"]}, separators=(",", ":"), sort_keys=True) + "\n")
    return 0
