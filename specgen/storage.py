"""Markdown-backed durable artifact store."""

from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile
from typing import Any, Mapping

from .errors import StorageError
from .models import canonical_json_bytes, sha256_json

_BLOCK_RE = re.compile(r"```specgen-data\n(.*?)\n```", re.DOTALL)


class MarkdownArtifactStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.index_path = self.root / "index.json"
        if not self.index_path.exists():
            self._write_json_atomic(self.index_path, {"artifacts": {}})

    def write(self, artifact_kind: str, artifact_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        path = self.path_for(artifact_kind, artifact_id)
        content_hash = sha256_json(payload)
        if path.exists():
            existing = self.extract(path.read_text(encoding="utf-8"))
            if sha256_json(existing) != content_hash:
                raise StorageError("conflicting artifact resubmission", error_code="ARTIFACT_CONFLICT")
            return {"path": str(path), "content_hash": content_hash, "status": "stored"}
        path.parent.mkdir(parents=True, exist_ok=True)
        body = self._markdown(payload)
        self._write_text_atomic(path, body)
        self._update_index(artifact_kind, artifact_id, path, content_hash)
        return {"path": str(path), "content_hash": content_hash, "status": "stored"}

    def read(self, artifact_kind: str, artifact_id: str) -> dict[str, Any]:
        path = self.path_for(artifact_kind, artifact_id)
        if not path.exists():
            raise StorageError("artifact file is missing", error_code="MISSING_ARTIFACT", path=str(path))
        return self.extract(path.read_text(encoding="utf-8"))

    def resume_index(self) -> dict[str, Any]:
        return json.loads(self.index_path.read_text(encoding="utf-8"))

    def path_for(self, artifact_kind: str, artifact_id: str) -> Path:
        return self.root / "artifacts" / _safe_name(artifact_kind) / f"{_safe_name(artifact_id)}.md"

    @staticmethod
    def extract(markdown: str) -> dict[str, Any]:
        matches = _BLOCK_RE.findall(markdown)
        if not matches:
            raise StorageError("missing specgen-data block", error_code="MISSING_DATA_BLOCK")
        if len(matches) > 1:
            raise StorageError("duplicate specgen-data blocks", error_code="DUPLICATE_DATA_BLOCK")
        try:
            value = json.loads(matches[0])
        except json.JSONDecodeError as exc:
            raise StorageError("malformed specgen-data JSON", error_code="MALFORMED_DATA_BLOCK") from exc
        if not isinstance(value, dict):
            raise StorageError("specgen-data JSON must be an object", error_code="NON_OBJECT_DATA_BLOCK")
        return value

    @staticmethod
    def _markdown(payload: Mapping[str, Any]) -> str:
        canonical = canonical_json_bytes(payload).decode("utf-8")
        return f"# Specgen Artifact\n\n```specgen-data\n{canonical}\n```\n"

    def _update_index(self, artifact_kind: str, artifact_id: str, path: Path, content_hash: str) -> None:
        index = self.resume_index()
        key = f"{artifact_kind}/{artifact_id}"
        index.setdefault("artifacts", {})[key] = {
            "artifact_kind": artifact_kind,
            "artifact_id": artifact_id,
            "path": str(path.relative_to(self.root)),
            "content_hash": content_hash,
        }
        self._write_json_atomic(self.index_path, index)

    @staticmethod
    def _write_text_atomic(path: Path, content: str) -> None:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=path.parent) as handle:
            handle.write(content)
            temp_name = handle.name
        Path(temp_name).replace(path)

    @staticmethod
    def _write_json_atomic(path: Path, value: Mapping[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps(value, indent=2, sort_keys=True) + "\n"
        MarkdownArtifactStore._write_text_atomic(path, content)


def _safe_name(value: str) -> str:
    if not value or any(char in value for char in "/\\"):
        raise StorageError("artifact kind and id must be safe path names", error_code="INVALID_ARTIFACT_PATH")
    return value
