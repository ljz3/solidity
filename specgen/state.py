"""In-memory gateway state and role visibility checks."""

from __future__ import annotations

from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass, field
import fcntl
import json
from pathlib import Path
import re
import tempfile
from typing import Any, Iterable, Iterator, Mapping

from .errors import ValidationError
from .models import ApprovedFragment, Category, IgnoredBlock, Receipt, sha256_json
from .storage import MarkdownArtifactStore
from .toon import ToonTable

_PREFIX_RE = re.compile(r"^[A-Z]{1,3}$")
_FINAL_ID_RE = re.compile(r"^([A-Z]{1,3})([1-9][0-9]*)$")


@dataclass(frozen=True)
class MCPSession:
    role: str
    session_id: str | None = None
    category_id: str | None = None
    fragment_allowlist: frozenset[str] = frozenset()
    context: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        allowed = {"master", "generator", "reviewer", "holistic"}
        if self.role not in allowed:
            raise ValidationError("unknown MCP session role", role=self.role)
        if self.role == "generator" and not self.category_id:
            raise ValidationError("generator sessions require category_id")
        if self.role in {"reviewer", "holistic"} and not self.fragment_allowlist:
            raise ValidationError(f"{self.role} sessions require a fragment allowlist")


class GatewayState:
    """Approved fragments, categories, assignments, and submitted artifacts."""

    def __init__(
        self,
        fragments: Iterable[ApprovedFragment],
        ignored_blocks: Iterable[IgnoredBlock] = (),
        *,
        source_hashes: Mapping[str, str] | None = None,
        artifact_store: MarkdownArtifactStore | None = None,
    ) -> None:
        fragment_list = list(fragments)
        self.fragments = OrderedDict((fragment.uid, fragment) for fragment in fragment_list)
        if len(self.fragments) != len(fragment_list):
            raise ValidationError("fragment UIDs must be unique")
        self.temporary_refs = {fragment.temporary_ref: fragment.uid for fragment in self.fragments.values()}
        self.source_hashes = OrderedDict(source_hashes or {})
        self.ignored_blocks = tuple(ignored_blocks)
        self.categories: OrderedDict[str, Category] = OrderedDict()
        self.categories["GEN"] = Category("GEN", "General", "General or cross-category fragments.")
        self.final_fragment_to_uid: dict[str, int] = {}
        self.uid_category_to_final: dict[tuple[int, str], str] = {}
        self.receipts: dict[tuple[str, str], Receipt] = {}
        self.artifacts: dict[tuple[str, str], Mapping[str, Any]] = {}
        self.session_descriptors: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self.artifact_store = artifact_store

    @classmethod
    def from_documents(
        cls,
        documents: Iterable[Any],
        *,
        artifact_store: MarkdownArtifactStore | None = None,
    ) -> "GatewayState":
        fragments: list[ApprovedFragment] = []
        ignored: list[IgnoredBlock] = []
        source_hashes: OrderedDict[str, str] = OrderedDict()
        next_uid = 1
        for document in documents:
            source_hashes[document.source_path] = document.source_hash
            for fragment in document.fragments:
                fragments.append(
                    ApprovedFragment(
                        next_uid,
                        fragment.text,
                        fragment.source_path,
                        fragment.start_line,
                        fragment.end_line,
                        fragment.section,
                    )
                )
                next_uid += 1
            ignored.extend(document.ignored_blocks)
        return cls(fragments, ignored, source_hashes=source_hashes, artifact_store=artifact_store)

    def session(
        self,
        role: str,
        *,
        session_id: str | None = None,
        category_id: str | None = None,
        fragment_allowlist: Iterable[str] = (),
        context: Mapping[str, Any] | None = None,
    ) -> MCPSession:
        return MCPSession(role, session_id, category_id, frozenset(fragment_allowlist), dict(context or {}))

    def register_session(self, session: MCPSession) -> None:
        if not session.session_id:
            raise ValidationError("MCP sessions require session_id for durable runtime")
        self.session_descriptors[session.session_id] = _session_to_snapshot(session)

    def session_from_id(self, session_id: str) -> MCPSession:
        descriptor = self.session_descriptors.get(session_id)
        if descriptor is None:
            raise ValidationError("unknown MCP session_id", session_id=session_id)
        return _session_from_snapshot(descriptor)

    def session_context(self, session: MCPSession, params: Mapping[str, Any] | None = None) -> Mapping[str, Any]:
        _validate_object(params or {}, set(), set())
        return OrderedDict(
            [
                ("session_id", session.session_id or ""),
                ("role", session.role),
                ("category_id", session.category_id or ""),
                ("fragment_allowlist", list(session.fragment_allowlist)),
                ("context", dict(session.context)),
            ]
        )

    def create_category(self, session: MCPSession, params: Mapping[str, Any]) -> Mapping[str, Any]:
        self._require_master(session)
        _validate_object(params, {"prefix", "name", "description"}, {"prefix", "name", "description"})
        prefix = params["prefix"]
        name = params["name"]
        description = params["description"]
        if not isinstance(prefix, str) or not _PREFIX_RE.match(prefix):
            raise ValidationError("category prefix must be one to three uppercase ASCII letters", error_code="INVALID_CATEGORY")
        if prefix == "GEN":
            raise ValidationError("GEN is reserved", error_code="INVALID_CATEGORY")
        if prefix in self.categories:
            raise ValidationError("duplicate category prefix", error_code="INVALID_CATEGORY")
        if not isinstance(name, str) or not name:
            raise ValidationError("category name must be a non-empty string")
        if not isinstance(description, str) or not description:
            raise ValidationError("category description must be a non-empty string")
        self.categories[prefix] = Category(prefix, name, description)
        return OrderedDict(
            [
                ("category_id", prefix),
                ("name", name),
                ("description", description),
                ("fragment_count", 0),
                ("next_fragment_id", f"{prefix}1"),
            ]
        )

    def assign_fragments(self, session: MCPSession, params: Mapping[str, Any]) -> Mapping[str, Any]:
        self._require_master(session)
        _validate_object(params, {"category_id", "fragment_refs"}, {"category_id", "fragment_refs"})
        category_id = params["category_id"]
        refs = params["fragment_refs"]
        if not isinstance(category_id, str) or category_id not in self.categories:
            raise ValidationError("unknown category", error_code="INVALID_CATEGORY")
        if not isinstance(refs, list) or not refs:
            raise ValidationError("fragment_refs must be a non-empty array")
        if len(set(refs)) != len(refs):
            raise ValidationError("fragment_refs must not contain duplicates")
        category = self.categories[category_id]
        planned: list[tuple[int, str, str]] = []
        assigned_uids = {uid for uid, _ in category.assignments}
        globally_assigned = {
            uid
            for existing_category in self.categories.values()
            for uid, _ in existing_category.assignments
        }
        next_number = category.next_fragment_number
        for ref in refs:
            if not isinstance(ref, str) or ref not in self.temporary_refs:
                raise ValidationError("unknown fragment ref", error_code="INVALID_FRAGMENT")
            uid = self.temporary_refs[ref]
            if uid in assigned_uids:
                raise ValidationError("fragment is already assigned to category", error_code="INVALID_FRAGMENT")
            if uid in globally_assigned:
                raise ValidationError("fragment is already assigned to another category", error_code="INVALID_FRAGMENT")
            final_id = f"{category_id}{next_number}"
            planned.append((uid, final_id, self.fragments[uid].text))
            assigned_uids.add(uid)
            next_number += 1
        for uid, final_id, _ in planned:
            category.assignments.append((uid, final_id))
            self.final_fragment_to_uid[final_id] = uid
            self.uid_category_to_final[(uid, category_id)] = final_id
        return OrderedDict(
            [
                ("category_id", category_id),
                ("assigned", ToonTable([{"fragment_id": fid, "text": text} for _, fid, text in planned], ("fragment_id", "text"))),
                ("next_fragment_id", category.next_fragment_id),
            ]
        )

    def list_fragments(self, session: MCPSession, params: Mapping[str, Any] | None = None) -> Mapping[str, Any]:
        params = params or {}
        if "category_id" in params:
            raise ValidationError("use category_ids, not category_id", error_code="INVALID_PARAMS")
        _validate_object(params, {"category_ids"}, set())
        if "category_ids" not in params and session.role == "master" and not self.all_fragments_assigned():
            rows = [{"ref": fragment.temporary_ref, "text": fragment.text} for fragment in self.fragments.values()]
            return OrderedDict([("ref_type", "temporary"), ("fragments", ToonTable(rows, ("ref", "text")))])
        category_ids = params.get("category_ids")
        if category_ids is None:
            ordered_categories = self._visible_category_order(session)
        else:
            ordered_categories = self._validate_category_ids(session, category_ids)
        rows: list[dict[str, str]] = []
        allowed = self._allowed_fragment_ids(session)
        for category_id in ordered_categories:
            for uid, final_id in self.categories[category_id].assignments:
                if final_id in allowed:  # pragma: no branch
                    rows.append({"category_id": category_id, "fragment_id": final_id, "text": self.fragments[uid].text})
        return OrderedDict([("ref_type", "final"), ("fragments", ToonTable(rows, ("category_id", "fragment_id", "text")))])

    def read_fragment(self, session: MCPSession, params: Mapping[str, Any]) -> Mapping[str, Any]:
        _validate_object(params, {"fragment_id"}, {"fragment_id"})
        fragment_id = params["fragment_id"]
        if not isinstance(fragment_id, str) or fragment_id not in self.final_fragment_to_uid:
            raise ValidationError("unknown fragment_id", error_code="INVALID_FRAGMENT")
        if fragment_id not in self._allowed_fragment_ids(session):
            raise ValidationError("fragment is not visible to this session", error_code="UNAUTHORIZED_FRAGMENT")
        return OrderedDict([("fragment_id", fragment_id), ("text", self.fragments[self.final_fragment_to_uid[fragment_id]].text)])

    def submit_artifact(self, session: MCPSession, params: Mapping[str, Any]) -> Mapping[str, Any]:
        _validate_object(params, {"artifact_kind", "artifact"}, {"artifact_kind", "artifact"})
        kind = params["artifact_kind"]
        artifact = params["artifact"]
        if not isinstance(kind, str) or not kind:
            raise ValidationError("artifact_kind must be a non-empty string")
        if not isinstance(artifact, Mapping):
            raise ValidationError("artifact must be an object")
        artifact_id = self._validate_artifact(session, kind, artifact)
        payload = OrderedDict([("artifact_kind", kind), ("artifact_id", artifact_id), ("artifact", dict(artifact))])
        content_hash = sha256_json(payload)
        existing = self.receipts.get((kind, artifact_id))
        if existing:
            if existing.content_hash != content_hash:
                raise ValidationError("conflicting artifact resubmission", error_code="ARTIFACT_CONFLICT")
            receipt = existing
        else:
            if self.artifact_store is not None:
                stored = self.artifact_store.write(kind, artifact_id, payload)
                content_hash = stored["content_hash"]
            receipt = Receipt(f"receipt-{artifact_id}-{kind}", kind, artifact_id, content_hash)
            self.receipts[(kind, artifact_id)] = receipt
            self.artifacts[(kind, artifact_id)] = payload
        return OrderedDict(
            [
                ("receipt_id", receipt.receipt_id),
                ("artifact_kind", kind),
                ("content_hash", receipt.content_hash),
                ("status", receipt.status),
            ]
        )

    def get_artifact(self, session: MCPSession, params: Mapping[str, Any] | None) -> Mapping[str, Any]:
        params = {} if params is None else params
        if not isinstance(params, Mapping):
            _validate_object(params, {"artifact_kind", "artifact_id"}, {"artifact_kind", "artifact_id"})
        if params:
            _validate_object(params, {"artifact_kind", "artifact_id"}, {"artifact_kind", "artifact_id"})
            kind = params["artifact_kind"]
            artifact_id = params["artifact_id"]
        else:
            kind, artifact_id = _default_artifact_ref(session)
        if not isinstance(kind, str) or not isinstance(artifact_id, str) or not kind or not artifact_id:
            raise ValidationError("artifact kind and id must be non-empty strings")
        key = (kind, artifact_id)
        if key not in self.artifacts:
            if self.artifact_store is None:
                raise ValidationError("artifact not found", error_code="MISSING_ARTIFACT")
            payload = self.artifact_store.read(kind, artifact_id)
            self.artifacts[key] = payload
            self.receipts[key] = Receipt(f"receipt-{artifact_id}-{kind}", kind, artifact_id, sha256_json(payload))
        receipt = self.receipts[key]
        return OrderedDict(
            [
                ("artifact_kind", kind),
                ("artifact_id", artifact_id),
                ("artifact", self.artifacts[key]["artifact"]),
                ("receipt", {"receipt_id": receipt.receipt_id, "content_hash": receipt.content_hash}),
            ]
        )

    def all_fragments_assigned(self) -> bool:
        assigned = {uid for category in self.categories.values() for uid, _ in category.assignments}
        return set(self.fragments) <= assigned

    def validate_all_fragments_assigned(self) -> None:
        assignments = [uid for category in self.categories.values() for uid, _ in category.assignments]
        if set(self.fragments) != set(assignments) or len(assignments) != len(set(assignments)):
            missing = [self.fragments[uid].temporary_ref for uid in self.fragments if uid not in set(assignments)]
            duplicate_uids = sorted({uid for uid in assignments if assignments.count(uid) > 1})
            raise ValidationError("every approved fragment must be assigned", missing=missing)

    def _validate_artifact(self, session: MCPSession, kind: str, artifact: Mapping[str, Any]) -> str:
        _reject_forbidden_citation_fields(artifact)
        artifact_id = artifact.get("artifact_id")
        if kind == "generator_batch":
            category_id = artifact.get("category_id")
            if session.role != "generator":
                raise ValidationError("generator_batch must be submitted by a generator", error_code="UNAUTHORIZED_ARTIFACT")
            if category_id != session.category_id:
                raise ValidationError("generator artifact category mismatch", error_code="CATEGORY_MISMATCH")
            claims = artifact.get("claims")
            invariants = artifact.get("invariants")
            if not isinstance(claims, list) or not isinstance(invariants, list):
                raise ValidationError("generator batch requires claims and invariants arrays")
            claim_ids = {item.get("claim_id") for item in claims if isinstance(item, Mapping)}
            if len(claim_ids) != len(claims):
                raise ValidationError("claims require unique claim_id values")
            if any(not isinstance(item, Mapping) or item.get("claim_id") not in claim_ids for item in invariants):
                raise ValidationError("invariants must reference generated claims")
            for item in claims:
                _require_fragment_ids(item)
                if not isinstance(item.get("claim_id"), str) or not item["claim_id"]:
                    raise ValidationError("claims require non-empty claim_id values")
            invariant_ids = set()
            for item in invariants:
                _require_fragment_ids(item)
                invariant_id = item.get("invariant_id")
                if not isinstance(invariant_id, str) or not invariant_id:
                    raise ValidationError("invariants require non-empty invariant_id values")
                if invariant_id in invariant_ids:
                    raise ValidationError("invariants require unique invariant_id values")
                invariant_ids.add(invariant_id)
            artifact_id = str(category_id)
        elif kind == "review":
            if session.role != "reviewer":
                raise ValidationError("review artifacts must be submitted by reviewers", error_code="UNAUTHORIZED_ARTIFACT")
            invariant_id = artifact.get("invariant_id")
            if not isinstance(invariant_id, str) or not invariant_id:
                raise ValidationError("review requires invariant_id")
            status = artifact.get("status")
            if status not in {"accepted", "rejected", "needs_revision"}:
                raise ValidationError("review status must be accepted, rejected, or needs_revision")
            _require_fragment_ids(artifact)
            artifact_id = invariant_id
        elif kind == "holistic":
            if session.role != "holistic":
                raise ValidationError("holistic artifacts must be submitted by holistic sessions", error_code="UNAUTHORIZED_ARTIFACT")
            if artifact.get("artifact_id", "final") != "final":
                raise ValidationError("holistic artifact_id must be final")
            status = artifact.get("status")
            if status not in {"accepted", "rejected", "needs_revision"}:
                raise ValidationError("holistic status must be accepted, rejected, or needs_revision")
            invariant_ids = artifact.get("invariant_ids")
            if not isinstance(invariant_ids, list) or not all(isinstance(item, str) and item for item in invariant_ids):
                raise ValidationError("holistic requires invariant_ids")
            _require_fragment_ids(artifact)
            artifact_id = "final"
        elif artifact_id is None:
            artifact_id = artifact.get("invariant_id") or artifact.get("category_id") or kind
        if not isinstance(artifact_id, str) or not artifact_id:
            raise ValidationError("artifact id could not be derived")
        cited = sorted(_extract_fragment_ids(artifact))
        if not cited:
            raise ValidationError("artifact must cite at least one fragment_id", error_code="INVALID_FRAGMENT")
        for fragment_id in cited:
            if fragment_id not in self.final_fragment_to_uid:
                raise ValidationError("artifact cites an unknown fragment", error_code="INVALID_FRAGMENT", fragment_id=fragment_id)
            if fragment_id not in self._allowed_fragment_ids(session):
                raise ValidationError("artifact cites a disallowed fragment", error_code="UNAUTHORIZED_FRAGMENT", fragment_id=fragment_id)
        return artifact_id

    def has_artifact(self, artifact_kind: str, artifact_id: str) -> bool:
        key = (artifact_kind, artifact_id)
        if key in self.receipts:
            return True
        if self.artifact_store is None:
            return False
        try:
            self.get_artifact(self.session("master"), {"artifact_kind": artifact_kind, "artifact_id": artifact_id})
            return True
        except Exception:
            return False

    def artifact_refs(self) -> dict[str, Any]:
        if self.artifact_store is None:
            return {}
        try:
            return self.artifact_store.resume_index().get("artifacts", {})
        except Exception:
            return {}

    def to_snapshot(self) -> dict[str, Any]:
        return {
            "version": 1,
            "source_hashes": dict(self.source_hashes),
            "fragments": [
                {
                    "uid": fragment.uid,
                    "text": fragment.text,
                    "source_path": fragment.source_path,
                    "start_line": fragment.start_line,
                    "end_line": fragment.end_line,
                    "section": list(fragment.section),
                    "content_hash": fragment.content_hash,
                }
                for fragment in self.fragments.values()
            ],
            "ignored_blocks": [
                {
                    "source_path": block.source_path,
                    "start_line": block.start_line,
                    "end_line": block.end_line,
                    "reason": block.reason,
                    "text": block.text,
                    "section": list(block.section),
                }
                for block in self.ignored_blocks
            ],
            "categories": [
                {
                    "category_id": category.category_id,
                    "name": category.name,
                    "description": category.description,
                    "assignments": [
                        {"uid": uid, "fragment_id": fragment_id}
                        for uid, fragment_id in category.assignments
                    ],
                }
                for category in self.categories.values()
            ],
            "sessions": dict(self.session_descriptors),
            "receipts": [
                {
                    "artifact_kind": receipt.artifact_kind,
                    "artifact_id": receipt.artifact_id,
                    "receipt_id": receipt.receipt_id,
                    "content_hash": receipt.content_hash,
                    "status": receipt.status,
                }
                for receipt in self.receipts.values()
            ],
            "artifact_refs": self.artifact_refs(),
        }

    @classmethod
    def from_snapshot(
        cls,
        snapshot: Mapping[str, Any],
        *,
        artifact_store: MarkdownArtifactStore | None = None,
    ) -> "GatewayState":
        fragments = [
            ApprovedFragment(
                int(item["uid"]),
                str(item["text"]),
                str(item["source_path"]),
                int(item["start_line"]),
                int(item["end_line"]),
                tuple(item.get("section", ())),
            )
            for item in snapshot.get("fragments", [])
        ]
        ignored = [
            IgnoredBlock(
                str(item["source_path"]),
                int(item["start_line"]),
                int(item["end_line"]),
                str(item["reason"]),
                str(item.get("text", "")),
                tuple(item.get("section", ())),
            )
            for item in snapshot.get("ignored_blocks", [])
        ]
        state = cls(fragments, ignored, source_hashes=snapshot.get("source_hashes", {}), artifact_store=artifact_store)
        state.categories = OrderedDict()
        for item in snapshot.get("categories", []):
            category_id = str(item["category_id"])
            category = Category(category_id, str(item["name"]), str(item["description"]))
            for assignment in item.get("assignments", []):
                uid = int(assignment["uid"])
                final_id = str(assignment["fragment_id"])
                category.assignments.append((uid, final_id))
                state.final_fragment_to_uid[final_id] = uid
                state.uid_category_to_final[(uid, category_id)] = final_id
            state.categories[category_id] = category
        if "GEN" not in state.categories:
            state.categories = OrderedDict([("GEN", Category("GEN", "General", "General or cross-category fragments.")), *state.categories.items()])
        state.session_descriptors = OrderedDict(
            (str(session_id), dict(descriptor))
            for session_id, descriptor in snapshot.get("sessions", {}).items()
        )
        for item in snapshot.get("receipts", []):
            receipt = Receipt(
                str(item["receipt_id"]),
                str(item["artifact_kind"]),
                str(item["artifact_id"]),
                str(item["content_hash"]),
                str(item.get("status", "stored")),
            )
            state.receipts[(receipt.artifact_kind, receipt.artifact_id)] = receipt
        return state

    def _visible_category_order(self, session: MCPSession) -> list[str]:
        if session.role == "master":
            return list(self.categories)
        if session.role == "generator":
            return [session.category_id] if session.category_id in self.categories else []
        visible = []
        allowlist = session.fragment_allowlist
        for category_id, category in self.categories.items():
            if any(final_id in allowlist for _, final_id in category.assignments):
                visible.append(category_id)
        return visible

    def _validate_category_ids(self, session: MCPSession, category_ids: Any) -> list[str]:
        if not isinstance(category_ids, list) or not category_ids:
            raise ValidationError("category_ids must be a non-empty array", error_code="INVALID_CATEGORY")
        if len(set(category_ids)) != len(category_ids):
            raise ValidationError("category_ids must not contain duplicates", error_code="INVALID_CATEGORY")
        visible = set(self._visible_category_order(session))
        validated: list[str] = []
        for category_id in category_ids:
            if not isinstance(category_id, str) or category_id not in self.categories or category_id not in visible:
                raise ValidationError("unknown or unauthorized category", error_code="INVALID_CATEGORY")
            validated.append(category_id)
        return validated

    def _allowed_fragment_ids(self, session: MCPSession) -> set[str]:
        if session.role == "master":
            return set(self.final_fragment_to_uid)
        if session.role == "generator":
            category = self.categories.get(session.category_id or "")
            return {final_id for _, final_id in category.assignments} if category else set()
        return set(session.fragment_allowlist)

    @staticmethod
    def _require_master(session: MCPSession) -> None:
        if session.role != "master":
            raise ValidationError("tool is only available to master sessions", error_code="UNAUTHORIZED_TOOL")


def _validate_object(params: Mapping[str, Any], allowed: set[str], required: set[str]) -> None:
    if not isinstance(params, Mapping):
        raise ValidationError("parameters must be an object")
    unknown = set(params) - allowed
    if unknown:
        raise ValidationError("unknown parameter", fields=sorted(unknown))
    missing = required - set(params)
    if missing:
        raise ValidationError("missing required parameter", fields=sorted(missing))
    if any(value is None for value in params.values()):
        raise ValidationError("null parameter values are not allowed")


def _default_artifact_ref(session: MCPSession) -> tuple[str, str]:
    if session.role != "reviewer":
        raise ValidationError("artifact.get requires artifact_kind and artifact_id", error_code="INVALID_PARAMS")
    kind = session.context.get("generator_artifact_kind", "generator_batch")
    artifact_id = session.context.get("generator_artifact_id")
    if not isinstance(kind, str) or not isinstance(artifact_id, str) or not kind or not artifact_id:
        raise ValidationError("reviewer session is missing generator artifact metadata", error_code="MISSING_CONTEXT")
    return kind, artifact_id


def _extract_fragment_ids(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, Mapping):
        for key, item in value.items():
            if key == "fragment_ids" and isinstance(item, list):
                for element in item:
                    if isinstance(element, str) and _FINAL_ID_RE.match(element):
                        found.add(element)
                    else:
                        found |= _extract_fragment_ids(element)
            else:
                found |= _extract_fragment_ids(item)
    elif isinstance(value, list):
        for item in value:
            found |= _extract_fragment_ids(item)
    return found


def _require_fragment_ids(value: Mapping[str, Any]) -> None:
    fragment_ids = value.get("fragment_ids")
    if not isinstance(fragment_ids, list) or not fragment_ids or not all(isinstance(item, str) and item for item in fragment_ids):
        raise ValidationError("artifact items require non-empty fragment_ids")


def _reject_forbidden_citation_fields(value: Any, path: str = "") -> None:
    forbidden = {
        "path",
        "paths",
        "source_path",
        "source_paths",
        "start_line",
        "end_line",
        "line",
        "lines",
        "span",
        "spans",
        "source_span",
        "source_spans",
        "excerpt",
        "excerpts",
        "section",
        "sections",
        "citations",
        "cited_fragment_ids",
        "fragment_id",
    }
    if isinstance(value, Mapping):
        for key, item in value.items():
            if key in forbidden:
                raise ValidationError("artifact contains forbidden citation field", field=f"{path}.{key}".strip("."))
            _reject_forbidden_citation_fields(item, f"{path}.{key}".strip("."))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _reject_forbidden_citation_fields(item, f"{path}[{index}]")


def _session_to_snapshot(session: MCPSession) -> dict[str, Any]:
    return {
        "session_id": session.session_id,
        "role": session.role,
        "category_id": session.category_id,
        "fragment_allowlist": sorted(session.fragment_allowlist),
        "context": dict(session.context),
    }


def _session_from_snapshot(snapshot: Mapping[str, Any]) -> MCPSession:
    return MCPSession(
        str(snapshot["role"]),
        str(snapshot.get("session_id") or ""),
        snapshot.get("category_id") if isinstance(snapshot.get("category_id"), str) else None,
        frozenset(snapshot.get("fragment_allowlist", [])),
        dict(snapshot.get("context", {})),
    )


class GatewayStateStore:
    def __init__(self, state_path: str | Path, *, artifact_store: MarkdownArtifactStore | None = None) -> None:
        self.state_path = Path(state_path)
        self.artifact_store = artifact_store or MarkdownArtifactStore(self.state_path.parent / "artifacts-md")
        self.lock_path = self.state_path.with_name(self.state_path.name + ".lock")

    def initialize(self, state: GatewayState) -> None:
        state.artifact_store = self.artifact_store
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a+", encoding="utf-8") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                self._write_snapshot_locked(state)
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    def load(self) -> GatewayState:
        with self.transaction(write=False) as state:
            return state

    @contextmanager
    def transaction(self, *, write: bool = True) -> Iterator[GatewayState]:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a+", encoding="utf-8") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            state = self._read_snapshot_locked()
            try:
                yield state
                if write:
                    self._write_snapshot_locked(state)
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    def _read_snapshot_locked(self) -> GatewayState:
        if not self.state_path.exists():
            raise ValidationError("gateway-state.json is missing", path=str(self.state_path))
        snapshot = json.loads(self.state_path.read_text(encoding="utf-8"))
        if not isinstance(snapshot, Mapping):
            raise ValidationError("gateway-state.json must contain an object", path=str(self.state_path))
        return GatewayState.from_snapshot(snapshot, artifact_store=self.artifact_store)

    def _write_snapshot_locked(self, state: GatewayState) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps(state.to_snapshot(), indent=2, sort_keys=True) + "\n"
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=self.state_path.parent) as handle:
            handle.write(content)
            temp_name = handle.name
        Path(temp_name).replace(self.state_path)
