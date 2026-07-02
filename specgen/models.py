"""Data models and validation helpers for specgen."""

from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable, Mapping

from .errors import ValidationError


@dataclass(frozen=True)
class ApprovedFragment:
    """A prose fragment approved for agent-visible evidence."""

    uid: int
    text: str
    source_path: str
    start_line: int
    end_line: int
    section: tuple[str, ...] = ()

    @property
    def temporary_ref(self) -> str:
        return f"U{self.uid}"

    @property
    def content_hash(self) -> str:
        return "sha256:" + sha256(self.text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class IgnoredBlock:
    """Internal-only skipped source range."""

    source_path: str
    start_line: int
    end_line: int
    reason: str
    text: str = ""
    section: tuple[str, ...] = ()


@dataclass(frozen=True)
class ParsedDocument:
    source_path: str
    source_hash: str
    fragments: tuple[ApprovedFragment, ...]
    ignored_blocks: tuple[IgnoredBlock, ...]


@dataclass
class Category:
    category_id: str
    name: str
    description: str
    assignments: list[tuple[int, str]] = field(default_factory=list)

    @property
    def next_fragment_number(self) -> int:
        return len(self.assignments) + 1

    @property
    def next_fragment_id(self) -> str:
        return f"{self.category_id}{self.next_fragment_number}"


@dataclass(frozen=True)
class Receipt:
    receipt_id: str
    artifact_kind: str
    artifact_id: str
    content_hash: str
    status: str = "stored"


def canonical_json_bytes(value: Mapping[str, Any]) -> bytes:
    """Return canonical JSON bytes used for hashes and durable storage."""

    import json

    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha256_json(value: Mapping[str, Any]) -> str:
    return "sha256:" + sha256(canonical_json_bytes(value)).hexdigest()


def source_span(
    path: str = "docs/example.rst",
    start_line: int = 1,
    end_line: int = 1,
    section: str = "Example",
    excerpt: str = "Static values must be encoded in-place.",
) -> dict[str, Any]:
    """Compatibility helper for older tests."""

    return {
        "path": path,
        "start_line": start_line,
        "end_line": end_line,
        "section": section,
        "excerpt": excerpt,
    }


def category_assignment(
    category_id: str = "ABI",
    name: str = "ABI Encoding",
    doc_paths: Iterable[str] = ("docs/example.rst",),
) -> dict[str, Any]:
    return {
        "category_id": category_id,
        "name": name,
        "definition": f"Normative statements related to {name}.",
        "doc_paths": list(doc_paths),
    }


def claim(
    claim_id: str = "ABI-C1",
    category_id: str = "ABI",
    span: dict[str, Any] | None = None,
    normalized_claim: str = "Static values must be encoded in-place.",
) -> dict[str, Any]:
    return {
        "claim_id": claim_id,
        "category_id": category_id,
        "normalized_claim": normalized_claim,
        "source_spans": [span or source_span()],
    }


def invariant(
    invariant_id: str = "ABI-I1",
    claim_id: str = "ABI-C1",
    category_id: str = "ABI",
    span: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "invariant_id": invariant_id,
        "claim_id": claim_id,
        "category_id": category_id,
        "controlled_prose": "Static values are encoded in-place.",
        "formal_expression": "For all static values, the cited in-place encoding rule holds.",
        "assumptions": [],
        "scope": {"docs_only": True, "source_paths": [(span or source_span())["path"]]},
        "applies_to": ["The cited Solidity documentation rule."],
        "exclusions": [],
        "source_spans": [span or source_span()],
        "derivation_rationale": "Derived from cited lines.",
        "confidence": "medium",
    }


def generator_batch_output(
    category_id: str = "ABI",
    category_name: str = "ABI Encoding",
    doc_paths: Iterable[str] = ("docs/example.rst",),
    claim_id: str = "ABI-C1",
    invariant_id: str = "ABI-I1",
    span: dict[str, Any] | None = None,
) -> dict[str, Any]:
    selected_span = span or source_span()
    return {
        "run_id": "run-1",
        "category_id": category_id,
        "category_name": category_name,
        "doc_paths": list(doc_paths),
        "claims": [claim(claim_id, category_id, selected_span)],
        "invariants": [invariant(invariant_id, claim_id, category_id, selected_span)],
        "generator_metadata": {"role": "generator", "model": "codex-cli"},
    }


def validate_category_plan(plan: Mapping[str, Any], selected_paths: Iterable[str]) -> dict[str, Any]:
    """Validate the legacy path-scoped category plan shape.

    This remains for compatibility, while the new gateway uses MCP category
    state as the source of truth.
    """

    if not isinstance(plan, Mapping):
        raise ValidationError("category plan must be an object")
    unknown = set(plan) - {"categories"}
    if unknown:
        raise ValidationError("category plan contains unknown fields", fields=sorted(unknown))
    categories = plan.get("categories")
    if not isinstance(categories, list) or not categories:
        raise ValidationError("category plan must contain categories")
    allowed = set(selected_paths)
    seen: set[str] = set()
    normalized = []
    for category in categories:
        if not isinstance(category, Mapping):
            raise ValidationError("category must be an object")
        if "claims" in category or "invariants" in category:
            raise ValidationError("master categories must not contain generated artifacts")
        category_id = category.get("category_id")
        name = category.get("name")
        definition = category.get("definition")
        doc_paths = category.get("doc_paths")
        if not all(isinstance(value, str) and value for value in (category_id, name, definition)):
            raise ValidationError("category id, name, and definition are required")
        if category_id in seen:
            raise ValidationError("duplicate category id", category_id=category_id)
        if not isinstance(doc_paths, list) or not doc_paths:
            raise ValidationError("category doc_paths must be a non-empty array", category_id=category_id)
        if any(not isinstance(path, str) or path not in allowed for path in doc_paths):
            raise ValidationError("category references unselected document", category_id=category_id)
        seen.add(category_id)
        normalized.append(
            {
                "category_id": category_id,
                "name": name,
                "definition": definition,
                "doc_paths": list(doc_paths),
            }
        )
    return {"categories": normalized}


def _span_overlaps(span: Mapping[str, Any], block: IgnoredBlock) -> bool:
    return (
        span.get("path") == block.source_path
        and isinstance(span.get("start_line"), int)
        and isinstance(span.get("end_line"), int)
        and span["start_line"] <= block.end_line
        and span["end_line"] >= block.start_line
    )


def validate_generator_batch_citations(
    batch: Mapping[str, Any],
    assigned_doc_paths: Iterable[str],
    ignored_blocks: Iterable[IgnoredBlock] = (),
) -> None:
    assigned = set(assigned_doc_paths)
    for collection_name in ("claims", "invariants"):
        for item in batch.get(collection_name, []):
            spans = item.get("source_spans", []) if isinstance(item, Mapping) else []
            for span in spans:
                if not isinstance(span, Mapping):
                    raise ValidationError("citation span must be an object")
                path = span.get("path")
                if path not in assigned:
                    raise ValidationError("citation references an out-of-scope document", path=path)
                for block in ignored_blocks:
                    if _span_overlaps(span, block):
                        raise ValidationError("citation overlaps an ignored source block", path=path)


def validate_generator_batch(batch: Mapping[str, Any], assigned_doc_paths: Iterable[str] | None = None) -> dict[str, Any]:
    if not isinstance(batch, Mapping):
        raise ValidationError("generator batch must be an object")
    required = {"category_id", "claims", "invariants"}
    missing = sorted(required - set(batch))
    if missing:
        raise ValidationError("generator batch missing required fields", fields=missing)
    claims = batch["claims"]
    invariants = batch["invariants"]
    if not isinstance(claims, list) or not isinstance(invariants, list):
        raise ValidationError("claims and invariants must be arrays")
    claim_ids = {
        item.get("claim_id")
        for item in claims
        if isinstance(item, Mapping) and isinstance(item.get("claim_id"), str)
    }
    if len(claim_ids) != len(claims):
        raise ValidationError("every claim requires a unique claim_id")
    for item in invariants:
        if not isinstance(item, Mapping) or item.get("claim_id") not in claim_ids:
            raise ValidationError("every invariant must reference a generated claim")
    if assigned_doc_paths is not None:
        validate_generator_batch_citations(batch, assigned_doc_paths)
    return dict(batch)


def validate_run(run_dir: str | Path) -> bool:
    path = Path(run_dir)
    if not path.exists():
        raise ValidationError("run directory does not exist", path=str(path))
    manifest = path / "manifest.json"
    if not manifest.exists():
        raise ValidationError("run manifest is missing", path=str(manifest))
    return True
