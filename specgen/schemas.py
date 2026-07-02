"""Closed JSON-schema descriptions for agent artifacts."""

from __future__ import annotations

from copy import deepcopy


_SCHEMAS = {
    "generator_batch": {
        "type": "object",
        "additionalProperties": False,
        "required": ["category_id", "claims", "invariants"],
        "properties": {
            "category_id": {"type": "string"},
            "claims": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["claim_id", "fragment_ids"],
                    "properties": {
                        "claim_id": {"type": "string"},
                        "text": {"type": "string"},
                        "fragment_ids": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "invariants": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["invariant_id", "claim_id", "fragment_ids"],
                    "properties": {
                        "invariant_id": {"type": "string"},
                        "claim_id": {"type": "string"},
                        "controlled_prose": {"type": "string"},
                        "fragment_ids": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
        },
    },
    "review": {
        "type": "object",
        "additionalProperties": False,
        "required": ["invariant_id", "status", "fragment_ids"],
        "properties": {
            "invariant_id": {"type": "string"},
            "status": {"type": "string", "enum": ["accepted", "rejected", "needs_revision"]},
            "rationale": {"type": "string"},
            "fragment_ids": {"type": "array", "items": {"type": "string"}},
        },
    },
    "holistic": {
        "type": "object",
        "additionalProperties": False,
        "required": ["artifact_id", "status", "invariant_ids", "fragment_ids"],
        "properties": {
            "artifact_id": {"type": "string", "const": "final"},
            "status": {"type": "string", "enum": ["accepted", "rejected", "needs_revision"]},
            "rationale": {"type": "string"},
            "invariant_ids": {"type": "array", "items": {"type": "string"}},
            "fragment_ids": {"type": "array", "items": {"type": "string"}},
        },
    },
}


def schema_for(name: str) -> dict:
    if name not in _SCHEMAS:
        raise KeyError(name)
    return deepcopy(_SCHEMAS[name])
