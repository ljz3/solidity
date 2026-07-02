"""JSON-RPC MCP facade for the specgen fragment gateway."""

from __future__ import annotations

from collections import OrderedDict
import argparse
import json
import sys
from typing import Any, Callable, Mapping

from .errors import SpecgenError, ValidationError
from .schemas import schema_for
from .state import GatewayState, GatewayStateStore, MCPSession
from .toon import dumps


class _DuplicateKey(ValueError):
    pass


class SpecgenMCPServer:
    def __init__(self, state: GatewayState | GatewayStateStore, session: MCPSession) -> None:
        self.state = state
        self.session = session

    def handle(self, raw_message: str) -> str:
        response = self.handle_json(raw_message)
        return "" if response is None else json.dumps(response, separators=(",", ":"), sort_keys=True)

    def handle_json(self, raw_message: str) -> dict[str, Any] | None:
        try:
            request = json.loads(raw_message, object_pairs_hook=_object_no_duplicates)
        except _DuplicateKey as exc:
            return _jsonrpc_error(None, -32600, "Invalid Request", str(exc))
        except json.JSONDecodeError as exc:
            return _jsonrpc_error(None, -32700, "Parse error", str(exc))
        if not isinstance(request, Mapping) or request.get("jsonrpc") != "2.0" or "method" not in request:
            return _jsonrpc_error(request.get("id") if isinstance(request, Mapping) else None, -32600, "Invalid Request", "invalid JSON-RPC envelope")
        request_id = request.get("id")
        method = request["method"]
        params = request.get("params", {})
        if method == "notifications/initialized":
            return None
        try:
            if method == "initialize":
                result = self._initialize(params)
            elif method == "tools/list":
                result = self._tools_list(params)
            elif method == "tools/call":
                result = self._tools_call(params)
            else:
                return _jsonrpc_error(request_id, -32601, "Method not found", f"unknown method: {method}")
        except ValidationError as exc:
            return _jsonrpc_error(request_id, -32602, "Invalid params", exc.message)
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    def _initialize(self, params: Mapping[str, Any]) -> Mapping[str, Any]:
        if params is None:
            params = {}
        if not isinstance(params, Mapping):
            raise ValidationError("initialize params must be an object")
        return {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "specgen", "version": "1.0.0"},
            "instructions": _instructions_for(self.session),
        }

    def _tools_list(self, params: Mapping[str, Any]) -> Mapping[str, Any]:
        if params not in ({}, None):
            if not isinstance(params, Mapping):
                raise ValidationError("tools/list params must be an object")
            unknown = set(params) - {"cursor", "_meta"}
            if unknown:
                raise ValidationError("tools/list contains unknown parameters")
        return {
            "tools": [_tool_descriptor(name, description, self.session) for name, description in _role_tools(self.session).items()]
        }

    def _tools_call(self, params: Mapping[str, Any]) -> Mapping[str, Any]:
        if not isinstance(params, Mapping):
            raise ValidationError("tools/call params must be an object")
        unknown = set(params) - {"name", "arguments", "_meta"}
        if unknown:
            raise ValidationError("tools/call contains unknown parameters")
        if "name" not in params or "arguments" not in params:
            raise ValidationError("tools/call requires name and arguments")
        name = params["name"]
        arguments = params["arguments"]
        if not isinstance(name, str) or not name:
            raise ValidationError("tool name must be a non-empty string")
        if not isinstance(arguments, Mapping):
            raise ValidationError("tool arguments must be an object")
        tools = _tool_handlers(self.state, self.session)
        if name not in tools:
            return _tool_error({"error_code": "UNKNOWN_TOOL", "message": f"unknown tool: {name}"})
        try:
            payload = tools[name](arguments)
        except SpecgenError as exc:
            return _tool_error(exc.to_payload())
        return _tool_content(payload, is_error=False)


def _tool_handlers(
    state_or_store: GatewayState | GatewayStateStore,
    session: MCPSession,
) -> dict[str, Callable[[Mapping[str, Any]], Mapping[str, Any]]]:
    def run(
        call: Callable[[GatewayState, MCPSession, Mapping[str, Any]], Mapping[str, Any]],
        args: Mapping[str, Any],
        *,
        write: bool,
    ) -> Mapping[str, Any]:
        if isinstance(state_or_store, GatewayStateStore):
            with state_or_store.transaction(write=write) as state:
                durable_session = state.session_from_id(session.session_id or "")
                return call(state, durable_session, args)
        return call(state_or_store, session, args)

    all_handlers: dict[str, Callable[[Mapping[str, Any]], Mapping[str, Any]]] = {
        "session.context": lambda args: run(lambda state, active, call_args: state.session_context(active, call_args), args, write=False),
        "fragment.list": lambda args: run(lambda state, active, call_args: state.list_fragments(active, call_args), args, write=False),
        "fragment.read": lambda args: run(lambda state, active, call_args: state.read_fragment(active, call_args), args, write=False),
        "category.create": lambda args: run(lambda state, active, call_args: state.create_category(active, call_args), args, write=True),
        "category.assign_fragments": lambda args: run(lambda state, active, call_args: state.assign_fragments(active, call_args), args, write=True),
        "artifact.submit": lambda args: run(lambda state, active, call_args: state.submit_artifact(active, call_args), args, write=True),
        "artifact.get": lambda args: run(lambda state, active, call_args: state.get_artifact(active, call_args), args, write=False),
    }
    return {name: all_handlers[name] for name in _role_tools(session)}


def _role_tools(session: MCPSession) -> OrderedDict[str, str]:
    tools: OrderedDict[str, str] = OrderedDict()
    tools["session.context"] = "Read this Specgen session's role, task metadata, and allowed evidence scope."
    if session.role == "master":
        tools["fragment.list"] = "List all approved fragments as master-only temporary refs before categorization."
        tools["category.create"] = "Create an empty fragment category."
        tools["category.assign_fragments"] = "Assign temporary fragment refs to exactly one category."
    elif session.role == "generator":
        tools["fragment.list"] = "List the fragments assigned to this generator category."
        tools["fragment.read"] = "Read one assigned fragment."
        tools["artifact.submit"] = "Submit the generator_batch artifact for this category."
    elif session.role == "reviewer":
        tools["fragment.list"] = "List fragments cited by the invariant under review."
        tools["fragment.read"] = "Read one visible cited fragment."
        tools["artifact.get"] = "Read stored generator artifacts needed for review."
        tools["artifact.submit"] = "Submit the review artifact."
    elif session.role == "holistic":  # pragma: no branch
        tools["fragment.list"] = "List fragments visible to final arbitration."
        tools["fragment.read"] = "Read one visible arbitration fragment."
        tools["artifact.get"] = "Read stored generator and review artifacts needed for final arbitration."
        tools["artifact.submit"] = "Submit the holistic final status artifact."
    return tools


def _tool_descriptor(name: str, description: str, session: MCPSession) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "inputSchema": _input_schema_for(name, session),
    }


def _input_schema_for(name: str, session: MCPSession) -> dict[str, Any]:
    empty = {"type": "object", "additionalProperties": False}
    schemas: dict[str, dict[str, Any]] = {
        "session.context": empty,
        "fragment.list": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "category_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional visible category ids to list.",
                }
            },
        },
        "fragment.read": {
            "type": "object",
            "additionalProperties": False,
            "required": ["fragment_id"],
            "properties": {"fragment_id": {"type": "string"}},
        },
        "category.create": {
            "type": "object",
            "additionalProperties": False,
            "required": ["prefix", "name", "description"],
            "properties": {
                "prefix": {"type": "string", "pattern": "^[A-Z]{1,3}$"},
                "name": {"type": "string"},
                "description": {"type": "string"},
            },
        },
        "category.assign_fragments": {
            "type": "object",
            "additionalProperties": False,
            "required": ["category_id", "fragment_refs"],
            "properties": {
                "category_id": {"type": "string"},
                "fragment_refs": {"type": "array", "items": {"type": "string"}},
            },
        },
        "artifact.get": _artifact_get_schema(session),
        "artifact.submit": _artifact_submit_schema(session),
    }
    return schemas.get(name, empty)


def _artifact_get_schema(session: MCPSession) -> dict[str, Any]:
    schema: dict[str, Any] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "artifact_kind": {"type": "string"},
            "artifact_id": {"type": "string"},
        },
    }
    if session.role == "reviewer":
        schema["description"] = "Call with {} to read the generator_batch named by session.context."
        schema["properties"]["artifact_kind"] = {"type": "string", "enum": ["generator_batch"]}
    else:
        schema["required"] = ["artifact_kind", "artifact_id"]
    return schema


def _artifact_submit_schema(session: MCPSession) -> dict[str, Any]:
    role_kind = {
        "generator": "generator_batch",
        "reviewer": "review",
        "holistic": "holistic",
    }.get(session.role)
    artifact_schema: dict[str, Any]
    if role_kind is None:
        artifact_kind_schema = {"type": "string"}
        artifact_schema = {"type": "object"}
    else:
        artifact_kind_schema = {
            "type": "string",
            "enum": [role_kind],
            "description": "Use this exact artifact kind from session.context.",
        }
        artifact_schema = schema_for(role_kind)
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["artifact_kind", "artifact"],
        "properties": {
            "artifact_kind": artifact_kind_schema,
            "artifact": artifact_schema,
        },
    }


def _instructions_for(session: MCPSession) -> str:
    common = (
        "Specgen evidence lives only in this MCP server. Use session.context first. "
        "Use fragment.list/read for evidence and artifact.submit for deliverables. "
        "Do not cite paths, spans, excerpts, sections, or final assistant text."
    )
    if session.role == "master":
        return (
            common
            + " Create categories, including optional empty ones, and assign every temporary fragment ref to exactly one total category, including GEN when appropriate."
        )
    if session.role == "generator":
        return (
            common
            + " Generate claims and invariants only for your category. Call artifact.submit with artifact_kind generator_batch and artifact {category_id, claims, invariants}; claims use claim_id/text/fragment_ids and invariants use invariant_id/claim_id/controlled_prose/fragment_ids. If submit returns an error, fix the tool arguments and submit again."
        )
    if session.role == "reviewer":
        return (
            common
            + " Review only the invariant named in session.context. Call artifact.get with {} to read the stored generator batch for this invariant. Call artifact.submit with artifact_kind review and artifact {invariant_id, status, rationale, fragment_ids}. If submit returns an error, fix the tool arguments and submit again."
        )
    if session.role == "holistic":
        return (
            common
            + " Resolve final status from stored artifacts. Call artifact.submit with artifact_kind holistic and artifact {artifact_id: final, status, rationale, invariant_ids, fragment_ids}. If submit returns an error, fix the tool arguments and submit again."
        )
    return common  # pragma: no cover


def _tool_content(payload: Mapping[str, Any], *, is_error: bool) -> Mapping[str, Any]:
    return {"content": [{"type": "text", "text": dumps(payload)}], "isError": is_error}


def _tool_error(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    return _tool_content(payload, is_error=True)


def _jsonrpc_error(request_id: Any, code: int, message: str, data: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message, "data": data}}


def _object_no_duplicates(pairs: list[tuple[str, Any]]) -> OrderedDict[str, Any]:
    result: OrderedDict[str, Any] = OrderedDict()
    for key, value in pairs:
        if key in result:
            raise _DuplicateKey(f"duplicate object field: {key}")
        result[key] = value
    return result


def run_stdio(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="specgen mcp-server")
    parser.add_argument("--state", required=True)
    parser.add_argument("--session-id", required=True)
    args = parser.parse_args(argv)
    store = GatewayStateStore(args.state)
    state = store.load()
    session = state.session_from_id(args.session_id)
    server = SpecgenMCPServer(store, session)
    for line in sys.stdin:
        response = server.handle(line)
        if response:
            sys.stdout.write(response + "\n")
            sys.stdout.flush()
    return 0
