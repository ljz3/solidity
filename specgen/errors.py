"""Typed errors used across specgen."""

from __future__ import annotations

from typing import Any


class SpecgenError(Exception):
    """Base class with deterministic error metadata."""

    error_code = "SPECGEN_ERROR"

    def __init__(self, message: str, *, error_code: str | None = None, **context: Any) -> None:
        super().__init__(message)
        if error_code is not None:
            self.error_code = error_code
        self.message = message
        self.context = dict(context)

    def to_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"error_code": self.error_code, "message": self.message}
        if self.context:
            payload["context"] = self.context
        return payload


class ValidationError(SpecgenError):
    error_code = "INVALID_PARAMS"


class StorageError(SpecgenError):
    error_code = "STORAGE_ERROR"


class HookBlocked(SpecgenError):
    error_code = "HOOK_BLOCKED"


class CodexCliError(SpecgenError):
    error_code = "CODEX_CLI_ERROR"
