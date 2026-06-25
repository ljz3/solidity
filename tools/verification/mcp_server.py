#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0

"""Local stdio MCP conductor for Solidity invariant verification tooling."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any


BACKEND_VERSION = "verification-tool/1"
MAX_ARTIFACT_BYTES = 64 * 1024


class Backend:
    def __init__(self) -> None:
        self.repo_root = Path(__file__).resolve().parents[2]
        self.verification_dir = self.repo_root / "verification"
        self.cmake_file = self.repo_root / "CMakeLists.txt"
        self.artifact_root = self.repo_root / ".invariant-runs"
        self.binary = self._find_backend()
        self.registry_snapshot = self._run_backend(["registry-json"])
        self.run_id = self.registry_snapshot["run_id"]
        self.registry_hash = self.registry_snapshot["registry_hash"]
        self.solidity_version = self.registry_snapshot["solidity_version"]
        self.invariants = {item["id"]: item for item in self.registry_snapshot["invariants"]}
        self.strategies = {item["id"]: item for item in self.registry_snapshot["strategies"]}
        self.statuses = {item_id: "registered" for item_id in self.invariants}
        self.jobs: dict[str, dict[str, Any]] = {}

    def _find_backend(self) -> Path:
        explicit = os.environ.get("VERIFICATION_BACKEND")
        candidates: list[Path] = []
        if explicit:
            candidates.append(Path(explicit))
        which = shutil.which("invariant-verifier")
        if which:
            candidates.append(Path(which))
        candidates.extend(
            [
                self.repo_root / "build-verification" / "tools" / "invariant-verifier",
                self.repo_root / "build" / "tools" / "invariant-verifier",
            ]
        )
        for candidate in candidates:
            if candidate.exists() and os.access(candidate, os.X_OK):
                return candidate
        raise RuntimeError("Cannot find invariant-verifier backend. Build the tools target or set VERIFICATION_BACKEND.")

    def _run_backend(self, args: list[str], allow_report_failure: bool = False) -> dict[str, Any]:
        command = [
            str(self.binary),
            *args,
            "--verification-dir",
            str(self.verification_dir),
            "--cmake",
            str(self.cmake_file),
            "--artifact-root",
            str(self.artifact_root),
        ]
        completed = subprocess.run(command, cwd=self.repo_root, check=False, text=True, capture_output=True)
        if completed.returncode != 0 and allow_report_failure and completed.stdout.strip():
            report = json.loads(completed.stdout)
            report["backend_exit_code"] = completed.returncode
            if completed.stderr.strip():
                report["backend_stderr"] = completed.stderr.strip()
            return report
        if completed.returncode != 0:
            raise RuntimeError(completed.stderr.strip() or completed.stdout.strip() or "backend command failed")
        return json.loads(completed.stdout)

    def envelope(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "registry_hash": self.registry_hash,
            "solidity_version": self.solidity_version,
            "backend_version": BACKEND_VERSION,
        }

    def list_invariants(self, filter_value: dict[str, Any] | None = None) -> dict[str, Any]:
        filter_value = filter_value or {}
        ids = set(filter_value.get("ids") or [])
        prefixes = set(filter_value.get("prefixes") or [])
        source_files = set(filter_value.get("source_files") or [])
        classes = set(filter_value.get("classes") or [])
        statuses = set(filter_value.get("statuses") or [])
        text = str(filter_value.get("text") or "").lower()
        matches = []
        for item_id, invariant in self.invariants.items():
            strategy = self.strategies[item_id]
            status = self.statuses[item_id]
            haystack = "\n".join(str(invariant.get(key, "")) for key in invariant).lower()
            if ids and item_id not in ids:
                continue
            if prefixes and item_id.split("-")[1] not in prefixes:
                continue
            if source_files and invariant["source_file"] not in source_files:
                continue
            if classes and strategy["class"] not in classes:
                continue
            if statuses and status not in statuses:
                continue
            if text and text not in haystack:
                continue
            matches.append(
                {
                    "id": item_id,
                    "title": invariant["title"],
                    "class": strategy["class"],
                    "source_file": invariant["source_file"],
                    "status": status,
                }
            )
        result = self.envelope()
        result["invariants"] = matches
        return result

    def show_invariant(self, item_id: str) -> dict[str, Any]:
        self._require_id(item_id)
        result = self.envelope()
        result["invariant"] = self.invariants[item_id]
        result["status"] = self.statuses[item_id]
        return result

    def show_strategy(self, item_id: str) -> dict[str, Any]:
        self._require_id(item_id)
        result = self.envelope()
        result["strategy"] = self.strategies[item_id]
        result["status"] = self.statuses[item_id]
        return result

    def launch_symbolic_job(self, ids: list[str], budget: dict[str, Any] | None = None) -> dict[str, Any]:
        self._require_ids(ids)
        backend_result = self._run_backend(["launch-symbolic", "--ids", ",".join(ids)])
        job = backend_result["job"]
        self.jobs[job["job_id"]] = job
        for item_id in ids:
            self.statuses[item_id] = "symbolic_inconclusive"
        result = self.envelope()
        result.update(job)
        result["budget"] = budget or {}
        return result

    def launch_fuzz_job(self, ids: list[str], budget: dict[str, Any] | None = None, corpus: str | None = None) -> dict[str, Any]:
        self._require_ids(ids)
        args = ["launch-fuzz", "--ids", ",".join(ids)]
        if corpus:
            args += ["--corpus", corpus]
        backend_result = self._run_backend(args)
        job = backend_result["job"]
        self.jobs[job["job_id"]] = job
        for item_id in job.get("created_symbolic_attempts", []):
            self.statuses[item_id] = "symbolic_inconclusive"
        for item_id in ids:
            self.statuses[item_id] = "blocked_by_tooling"
        result = self.envelope()
        result.update(job)
        result["budget"] = budget or {}
        return result

    def run_invariant_tests(self, arguments: dict[str, Any]) -> dict[str, Any]:
        ids = [str(item) for item in arguments.get("ids") or []]
        classes = [str(item) for item in arguments.get("classes") or []]
        if ids:
            self._require_ids(ids)
        args = ["test"]
        if ids:
            args += ["--ids", ",".join(ids)]
        if classes:
            args += ["--classes", ",".join(classes)]
        if "seed" in arguments:
            args += ["--seed", str(int(arguments["seed"]))]

        mode_supplied = False
        if "iterations" in arguments and arguments["iterations"] is not None:
            args += ["--iterations", str(int(arguments["iterations"]))]
            mode_supplied = True
        if "seconds" in arguments and arguments["seconds"] is not None:
            args += ["--seconds", str(int(arguments["seconds"]))]
            mode_supplied = True
        if bool(arguments.get("smoke")):
            args += ["--smoke"]
            mode_supplied = True
        if not mode_supplied:
            args += ["--smoke"]
        if arguments.get("vm"):
            args += ["--vm", str(arguments["vm"])]

        result = self._run_backend(args, allow_report_failure=True)
        statuses = result.get("statuses_by_invariant") or {}
        for item_id in result.get("selected_ids", []):
            self.statuses[item_id] = str(statuses.get(item_id) or ("symbolic_counterexample" if result.get("failed_cases", 0) else "symbolic_proved"))
        return result

    def job_status(self, job_id: str) -> dict[str, Any]:
        if job_id not in self.jobs:
            raise RuntimeError(f"Unknown job_id: {job_id}")
        result = self.envelope()
        result.update(self.jobs[job_id])
        return result

    def get_job_artifacts(self, job_id: str, kind: str = "all", offset: int = 0, limit: int = MAX_ARTIFACT_BYTES) -> dict[str, Any]:
        if job_id not in self.jobs:
            raise RuntimeError(f"Unknown job_id: {job_id}")
        root = Path(self.jobs[job_id]["artifact_directory"])
        directories = {
            "logs": ["logs"],
            "queries": ["queries"],
            "counterexamples": ["counterexamples", "minimized-inputs"],
            "coverage": ["coverage"],
            "reports": ["reports"],
            "all": ["logs", "queries", "counterexamples", "coverage", "reports", "minimized-inputs", "jobs"],
        }
        if kind not in directories:
            raise RuntimeError(f"Unknown artifact kind: {kind}")
        artifacts = []
        remaining = min(limit, MAX_ARTIFACT_BYTES)
        for dirname in directories[kind]:
            directory = root / dirname
            if not directory.is_dir():
                continue
            for path in sorted(directory.iterdir()):
                if not path.is_file():
                    continue
                entry: dict[str, Any] = {"path": str(path), "size_bytes": path.stat().st_size}
                if remaining > 0:
                    data = path.read_bytes()
                    chunk = data[offset : offset + remaining]
                    entry["content_offset"] = offset
                    entry["content"] = chunk.decode("utf-8", errors="replace")
                    entry["next_content_offset"] = offset + len(chunk) if offset + len(chunk) < len(data) else None
                    remaining -= len(chunk)
                artifacts.append(entry)
        result = self.envelope()
        result["job_id"] = job_id
        result["kind"] = kind
        result["artifacts"] = artifacts
        return result

    def explain_strategy(self, item_id: str) -> dict[str, Any]:
        self._require_id(item_id)
        strategy = self.strategies[item_id]
        result = self.envelope()
        result["id"] = item_id
        result["explanation"] = (
            f"{item_id} is classified as {strategy['class']}. "
            f"The symbolic-first builder is {strategy['symbolic_builder']} with a "
            f"{strategy['symbolic_timeout_seconds']}s default timeout. "
            f"If that attempt is unsupported, incomplete, inconclusive, or timed out, "
            f"the scheduled fallback class is {strategy['fuzz_fallback']}."
        )
        result["strategy"] = strategy
        result["status"] = self.statuses[item_id]
        return result

    def progress_report(self, run_id: str, format_value: str = "json") -> dict[str, Any] | str:
        if run_id != self.run_id:
            raise RuntimeError(f"Unknown run_id: {run_id}")
        by_status = Counter(self.statuses.values())
        by_source = Counter(item["source_file"] for item in self.invariants.values())
        by_class = Counter(strategy["class"] for strategy in self.strategies.values())
        by_strategy = Counter(strategy["symbolic_builder"] for strategy in self.strategies.values())
        report = self.envelope()
        report["total_invariants"] = len(self.invariants)
        report["counts_by_status"] = dict(sorted(by_status.items()))
        report["counts_by_source_file"] = dict(sorted(by_source.items()))
        report["counts_by_class"] = dict(sorted(by_class.items()))
        report["counts_by_symbolic_strategy"] = dict(sorted(by_strategy.items()))
        if format_value == "json":
            return report
        if format_value != "markdown":
            raise RuntimeError(f"Unknown progress report format: {format_value}")
        lines = [
            "# Verification Progress",
            "",
            f"- Run ID: `{self.run_id}`",
            f"- Registry hash: `{self.registry_hash}`",
            f"- Solidity version: `{self.solidity_version}`",
            f"- Total invariants: {len(self.invariants)}",
            "",
            "## Counts by status",
            "",
        ]
        lines.extend(f"- `{key}`: {value}" for key, value in sorted(by_status.items()))
        return "\n".join(lines) + "\n"

    def _require_id(self, item_id: str) -> None:
        if item_id not in self.invariants:
            raise RuntimeError(f"Unknown invariant ID: {item_id}")

    def _require_ids(self, ids: list[str]) -> None:
        if not ids:
            raise RuntimeError("At least one invariant ID is required.")
        for item_id in ids:
            self._require_id(item_id)


backend: Backend | None = None


def read_message() -> dict[str, Any] | None:
    headers: dict[str, str] = {}
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        line = line.rstrip(b"\r\n")
        if not line:
            break
        name, value = line.decode("ascii").split(":", 1)
        headers[name.lower()] = value.strip()
    length = int(headers.get("content-length", "0"))
    if length == 0:
        return None
    return json.loads(sys.stdin.buffer.read(length).decode("utf-8"))


def write_message(message: dict[str, Any]) -> None:
    payload = json.dumps(message, separators=(",", ":")).encode("utf-8")
    sys.stdout.buffer.write(f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii"))
    sys.stdout.buffer.write(payload)
    sys.stdout.buffer.flush()


def tool_result(value: Any) -> dict[str, Any]:
    text = value if isinstance(value, str) else json.dumps(value, indent=2, sort_keys=True)
    return {"content": [{"type": "text", "text": text}]}


def handle_call(name: str, arguments: dict[str, Any]) -> Any:
    assert backend is not None
    if name == "list_invariants":
        return backend.list_invariants(arguments.get("filter"))
    if name == "show_invariant":
        return backend.show_invariant(arguments["id"])
    if name == "show_strategy":
        return backend.show_strategy(arguments["id"])
    if name == "launch_symbolic_job":
        return backend.launch_symbolic_job(arguments["ids"], arguments.get("budget"))
    if name == "launch_fuzz_job":
        return backend.launch_fuzz_job(arguments["ids"], arguments.get("budget"), arguments.get("corpus"))
    if name == "run_invariant_tests":
        return backend.run_invariant_tests(arguments)
    if name == "job_status":
        return backend.job_status(arguments["job_id"])
    if name == "get_job_artifacts":
        return backend.get_job_artifacts(
            arguments["job_id"],
            arguments.get("kind", "all"),
            int(arguments.get("offset", 0)),
            int(arguments.get("limit", MAX_ARTIFACT_BYTES)),
        )
    if name == "explain_strategy":
        return backend.explain_strategy(arguments["id"])
    if name == "progress_report":
        return backend.progress_report(arguments["run_id"], arguments.get("format", "json"))
    raise RuntimeError(f"Unknown tool: {name}")


def main() -> None:
    global backend
    try:
        backend = Backend()
    except Exception as exc:  # MCP clients surface initialize errors poorly; keep stderr explicit.
        print(f"verification MCP server failed to start: {exc}", file=sys.stderr)
        raise

    while True:
        message = read_message()
        if message is None:
            return
        method = message.get("method")
        message_id = message.get("id")
        try:
            if method == "initialize":
                result = {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "solidity-verification", "version": BACKEND_VERSION},
                }
            elif method == "tools/list":
                result = {"tools": backend._run_backend(["mcp-schema"])}
            elif method == "tools/call":
                params = message.get("params") or {}
                result = tool_result(handle_call(params["name"], params.get("arguments") or {}))
            elif method == "notifications/initialized":
                continue
            else:
                raise RuntimeError(f"Unsupported method: {method}")
            if message_id is not None:
                write_message({"jsonrpc": "2.0", "id": message_id, "result": result})
        except Exception as exc:
            if message_id is not None:
                write_message({"jsonrpc": "2.0", "id": message_id, "error": {"code": -32000, "message": str(exc)}})


if __name__ == "__main__":
    main()
