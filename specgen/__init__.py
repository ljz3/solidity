"""Specgen fragment gateway.

The package exposes a small, dependency-free implementation of the fragment
gateway described in ``specgen/SPEC.md``.  Public APIs are intentionally Python
objects so tests and the CLI can exercise the same code without live Codex or
network access.
"""

from .docs import parse_rst_document, selected_doc_paths
from .errors import SpecgenError, StorageError, ValidationError
from .hooks import HookDecision, HookPolicy
from .mcp import SpecgenMCPServer
from .models import ApprovedFragment, IgnoredBlock, ParsedDocument
from .state import GatewayState, MCPSession
from .storage import MarkdownArtifactStore

__all__ = [
    "ApprovedFragment",
    "GatewayState",
    "HookDecision",
    "HookPolicy",
    "IgnoredBlock",
    "MCPSession",
    "MarkdownArtifactStore",
    "ParsedDocument",
    "SpecgenError",
    "SpecgenMCPServer",
    "StorageError",
    "ValidationError",
    "parse_rst_document",
    "selected_doc_paths",
]
