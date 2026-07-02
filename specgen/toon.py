"""Small deterministic TOON serializer for AI-facing MCP content."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ToonTable:
    rows: Sequence[Mapping[str, Any]]
    fields: tuple[str, ...]


def dumps(value: Mapping[str, Any]) -> str:
    lines = _mapping_lines(value, 0)
    return "\n".join(lines) + "\n"


def _mapping_lines(value: Mapping[str, Any], indent: int) -> list[str]:
    lines: list[str] = []
    pad = " " * indent
    for key, item in value.items():
        if isinstance(item, ToonTable):
            lines.extend(_table_lines(key, item, indent))
        elif _is_uniform_object_array(item):
            table = ToonTable(item, tuple(item[0].keys()) if item else ())
            lines.extend(_table_lines(key, table, indent))
        elif isinstance(item, Mapping):
            lines.append(f"{pad}{key}:")
            lines.extend(_mapping_lines(item, indent + 2))
        elif isinstance(item, list):
            lines.append(f"{pad}{key}[{len(item)}]:")
            for element in item:
                lines.append(f"{pad}  - {_scalar(element)}")
        else:
            lines.append(f"{pad}{key}: {_scalar(item)}")
    return lines


def _is_uniform_object_array(value: Any) -> bool:
    if not isinstance(value, list) or not value:
        return False
    if not all(isinstance(item, Mapping) for item in value):
        return False
    fields = tuple(value[0].keys())
    return all(tuple(item.keys()) == fields for item in value)


def _table_lines(key: str, table: ToonTable, indent: int) -> list[str]:
    pad = " " * indent
    fields = ",".join(table.fields)
    lines = [f"{pad}{key}[{len(table.rows)}]{{{fields}}}:"]
    for row in table.rows:
        values = ",".join(_scalar(row[field], table=True) for field in table.fields)
        lines.append(f"{pad}  {values}")
    return lines


def _scalar(value: Any, *, table: bool = False) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if _needs_quotes(text, table=table):
        return _quote(text)
    return text


def _needs_quotes(text: str, *, table: bool) -> bool:
    if text == "" or text != text.strip():
        return True
    if "\n" in text or "\r" in text or "\t" in text:
        return True
    if table and "," in text:
        return True
    return any(ord(char) < 32 for char in text)


def _quote(text: str) -> str:
    escaped = (
        text.replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
        .replace('"', '\\"')
    )
    return f'"{escaped}"'
