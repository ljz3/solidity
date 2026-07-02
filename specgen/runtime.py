"""Structured run logging, transcripts, and usage aggregation."""

from __future__ import annotations

from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import time
from typing import Any, Iterable, Iterator, Mapping

from .errors import SpecgenError

RUN_EVENT_TYPES = {
    "pipeline_step_completed",
    "pipeline_step_failed",
    "pipeline_step_skipped",
    "session_started",
    "session_ended",
    "error",
}
TRANSCRIPT_EVENT_TYPES = {
    "session_start",
    "user_prompt",
    "assistant_message",
    "tool_call",
    "tool_result",
    "reasoning",
    "thinking",
    "session_usage",
    "error",
    "session_end",
}
TOKEN_FIELDS = (
    "input_tokens",
    "cached_input_tokens",
    "output_tokens",
    "reasoning_tokens",
    "total_tokens",
)


class RunLogger:
    def __init__(self, run_dir: str | Path, run_id: str) -> None:
        self.run_dir = Path(run_dir)
        self.run_id = run_id
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.run_dir / "events.jsonl"
        self.seq = self._load_seq()
        self._handle = self.path.open("a", encoding="utf-8")

    def close(self) -> None:
        self._handle.close()

    @contextmanager
    def step(self, step_number: int, step_name: str) -> Iterator[None]:
        started = time.time()
        try:
            yield
        except Exception as exc:
            self.pipeline_step_failed(step_number, step_name, started, time.time(), exc)
            raise
        else:
            self.pipeline_step_completed(step_number, step_name, started, time.time())

    def pipeline_step_completed(self, step_number: int, step_name: str, start_time: float, end_time: float) -> None:
        self._step_event("pipeline_step_completed", step_number, step_name, "completed", start_time, end_time)

    def pipeline_step_failed(self, step_number: int, step_name: str, start_time: float, end_time: float, error: Exception) -> None:
        self._step_event("pipeline_step_failed", step_number, step_name, "failed", start_time, end_time, {"error_type": type(error).__name__, "message": str(error)})

    def pipeline_step_skipped(self, step_number: int, step_name: str, reason: str) -> None:
        now = time.time()
        self._step_event("pipeline_step_skipped", step_number, step_name, "skipped", now, now, {"reason": reason})

    def session_started(self, session_role: str, transcript_label: str, **payload: Any) -> None:
        data = {"session_role": session_role, "transcript_label": transcript_label, "status": "started", **payload}
        self._append("session_started", data)

    def session_ended(self, session_role: str, transcript_label: str, status: str, start_time: float, end_time: float, **payload: Any) -> None:
        data = {
            "session_role": session_role,
            "transcript_label": transcript_label,
            "status": status,
            "start_time": _iso(start_time),
            "end_time": _iso(end_time),
            "duration": round(end_time - start_time, 6),
            **payload,
        }
        self._append("session_ended", data)

    def error(self, error_type: str, message: str, **context: Any) -> None:
        self._append("error", {"error_type": error_type, "message": message, **context})

    def _step_event(
        self,
        event_type: str,
        step_number: int,
        step_name: str,
        status: str,
        start_time: float,
        end_time: float,
        extra: Mapping[str, Any] | None = None,
    ) -> None:
        payload = {
            "run_id": self.run_id,
            "step_number": step_number,
            "step_name": step_name,
            "status": status,
            "start_time": _iso(start_time),
            "end_time": _iso(end_time),
            "duration": round(end_time - start_time, 6),
        }
        if extra:
            payload.update(extra)
        self._append(event_type, payload)

    def _append(self, event_type: str, payload: Mapping[str, Any]) -> None:
        if event_type not in RUN_EVENT_TYPES:
            raise SpecgenError("invalid run event type")
        self.seq += 1
        record = {
            "seq": self.seq,
            "timestamp": _iso(time.time()),
            "run_id": self.run_id,
            "event_type": event_type,
            "payload": dict(payload),
        }
        self._handle.write(json.dumps(record, sort_keys=True) + "\n")
        self._handle.flush()

    def _load_seq(self) -> int:
        if not self.path.exists():
            return 0
        valid_lines: list[str] = []
        corrupt = False
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                json.loads(line)
            except json.JSONDecodeError:
                corrupt = True
                break
            valid_lines.append(line)
        if corrupt:
            self.path.write_text("\n".join(valid_lines) + ("\n" if valid_lines else ""), encoding="utf-8")
        seq = len(valid_lines)
        if corrupt:
            with self.path.open("a", encoding="utf-8") as handle:
                record = {
                    "seq": seq + 1,
                    "timestamp": _iso(time.time()),
                    "run_id": self.run_id,
                    "event_type": "error",
                    "payload": {"error_type": "CorruptTail", "message": "ignored partial JSONL tail"},
                }
                handle.write(json.dumps(record, sort_keys=True) + "\n")
            return seq + 1
        return seq


class TranscriptRecorder:
    def __init__(
        self,
        run_dir: str | Path,
        run_id: str,
        label: str,
        session_role: str,
        *,
        model: str | None = None,
        category_id: str | None = None,
        fragment_allowlist: Iterable[str] = (),
        internal_session_id: str | None = None,
    ) -> None:
        self.run_dir = Path(run_dir)
        self.run_id = run_id
        self.label = label
        self.session_role = session_role
        self.model = model
        self.category_id = category_id
        self.fragment_allowlist = list(fragment_allowlist)
        self.internal_session_id = internal_session_id
        self.dir = self.run_dir / "transcripts" / label
        self.dir.mkdir(parents=True, exist_ok=True)
        self.transcript_path = self.dir / "transcript.jsonl"
        self.stdout_path = self.dir / "stdout.log"
        self.stderr_path = self.dir / "stderr.log"
        self.meta_path = self.dir / "meta.json"
        self.usage_path = self.dir / "usage.json"
        self.seq = 0
        self.start_time = time.time()
        self.end_time: float | None = None
        self.status = "started"
        self._write_meta()
        self.record("session_start", {"status": "started"})

    def record(self, event_type: str, payload: Mapping[str, Any]) -> None:
        if event_type not in TRANSCRIPT_EVENT_TYPES:
            raise SpecgenError("invalid transcript event type")
        self.seq += 1
        record = {
            "seq": self.seq,
            "timestamp": _iso(time.time()),
            "run_id": self.run_id,
            "transcript_label": self.label,
            "session_role": self.session_role,
            "event_type": event_type,
            "payload": dict(payload),
        }
        with self.transcript_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")

    def write_streams(self, stdout: str = "", stderr: str = "") -> None:
        self.stdout_path.write_text(stdout, encoding="utf-8")
        self.stderr_path.write_text(stderr, encoding="utf-8")

    def end(self, usage: Mapping[str, Any] | None = None, *, status: str = "completed") -> dict[str, Any]:
        self.status = status
        self.end_time = time.time()
        normalized = normalize_usage(usage, self.model)
        write_json_atomic(self.usage_path, normalized)
        self.record("session_usage", normalized)
        self.record("session_end", {"status": status})
        self._write_meta()
        return normalized

    def _write_meta(self) -> None:
        end_time = self.end_time or self.start_time
        meta = {
            "run_id": self.run_id,
            "transcript_label": self.label,
            "session_role": self.session_role,
            "internal_codex_session_id": self.internal_session_id,
            "assigned_category_id": self.category_id,
            "fragment_allowlist": self.fragment_allowlist,
            "model": self.model,
            "status": self.status,
            "start_time": _iso(self.start_time),
            "end_time": _iso(end_time) if self.end_time else None,
            "duration": round(end_time - self.start_time, 6) if self.end_time else None,
        }
        write_json_atomic(self.meta_path, meta)


@dataclass(frozen=True)
class TranscriptSchedule:
    master: str
    generators: OrderedDict[str, str]
    reviewers: OrderedDict[str, str]
    holistic: str | None

    def labels(self) -> list[str]:
        labels = [self.master]
        labels.extend(self.generators.values())
        labels.extend(self.reviewers.values())
        if self.holistic:
            labels.append(self.holistic)
        return labels


def plan_transcript_labels(
    category_ids: Iterable[str],
    invariant_ids: Iterable[str] = (),
    *,
    include_holistic: bool = True,
) -> TranscriptSchedule:
    ordinal = 0
    master = f"{ordinal:02d}-master"
    ordinal += 1
    generators: OrderedDict[str, str] = OrderedDict()
    for category_id in sorted(category_ids):
        generators[category_id] = f"{ordinal:02d}-generator-{category_id}"
        ordinal += 1
    reviewers: OrderedDict[str, str] = OrderedDict()
    for invariant_id in sorted(invariant_ids):
        reviewers[invariant_id] = f"{ordinal:02d}-reviewer-{invariant_id}"
        ordinal += 1
    holistic = f"{ordinal:02d}-holistic" if include_holistic else None
    return TranscriptSchedule(master, generators, reviewers, holistic)


def retry_label(label: str, retry_number: int) -> str:
    return f"{label}-retry-{retry_number}"


def normalize_usage(usage: Mapping[str, Any] | None, model: str | None) -> dict[str, Any]:
    if usage is None:
        return {
            "available": False,
            "model": model,
            "input_tokens": None,
            "cached_input_tokens": None,
            "output_tokens": None,
            "reasoning_tokens": None,
            "total_tokens": None,
            "total_tokens_computed": False,
            "missing_reason": "usage unavailable",
        }
    normalized = {
        "available": True,
        "model": usage.get("model", model),
        "input_tokens": _nonnegative_or_none(usage.get("input_tokens")),
        "cached_input_tokens": _nonnegative_or_none(usage.get("cached_input_tokens")),
        "output_tokens": _nonnegative_or_none(usage.get("output_tokens")),
        "reasoning_tokens": _nonnegative_or_none(usage.get("reasoning_tokens")),
        "total_tokens": _nonnegative_or_none(usage.get("total_tokens")),
        "total_tokens_computed": False,
        "missing_reason": None,
    }
    if normalized["total_tokens"] is None:
        components = [
            normalized["input_tokens"],
            normalized["cached_input_tokens"],
            normalized["output_tokens"],
            normalized["reasoning_tokens"],
        ]
        if all(isinstance(value, int) for value in components):
            normalized["total_tokens"] = sum(components)
            normalized["total_tokens_computed"] = True
    return normalized


def aggregate_usage(run_dir: str | Path) -> dict[str, Any]:
    root = Path(run_dir)
    models: dict[str, dict[str, int]] = {}
    unavailable: list[str] = []
    for usage_path in sorted((root / "transcripts").glob("*/usage.json")):
        usage = json.loads(usage_path.read_text(encoding="utf-8"))
        label = usage_path.parent.name
        if not usage.get("available"):
            unavailable.append(label)
            continue
        model = usage.get("model") or "unknown"
        entry = models.setdefault(model, {"session_count": 0, **{field: 0 for field in TOKEN_FIELDS}})
        entry["session_count"] += 1
        for field in TOKEN_FIELDS:
            value = usage.get(field)
            if isinstance(value, int):
                entry[field] += value
    ordered_models = OrderedDict((name, models[name]) for name in sorted(models, key=lambda item: (item == "unknown", item)))
    totals = {"session_count": 0, **{field: 0 for field in TOKEN_FIELDS}}
    for entry in ordered_models.values():
        for key in totals:
            totals[key] += entry[key]
    aggregate = {
        "generated_at": _iso(time.time()),
        "models": ordered_models,
        "unavailable_sessions": unavailable,
        "totals": totals,
    }
    write_json_atomic(root / "usage_by_model.json", aggregate)
    return aggregate


def format_usage_summary(aggregate: Mapping[str, Any]) -> str:
    lines = ["Token usage by model:"]
    for model, entry in aggregate.get("models", {}).items():
        lines.append(f"{model}: sessions={entry['session_count']} total_tokens={entry['total_tokens']}")
    if aggregate.get("unavailable_sessions"):
        lines.append("unavailable: " + ", ".join(aggregate["unavailable_sessions"]))
    return "\n".join(lines)


def write_json_atomic(path: str | Path, value: Mapping[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=target.parent) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temp_name = handle.name
    Path(temp_name).replace(target)


def _nonnegative_or_none(value: Any) -> int | None:
    return value if isinstance(value, int) and value >= 0 else None


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()
