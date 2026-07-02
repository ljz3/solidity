"""RST source selection and parsing."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import re
from typing import Iterable

from .models import ApprovedFragment, IgnoredBlock, ParsedDocument

_HEADING_CHARS = set("=-~`^\"'")
_DIRECTIVE_RE = re.compile(r"^\s*\.\.\s+([A-Za-z0-9_-]+)::")
_SKIP_DIRECTIVES = {
    "code-block",
    "sourcecode",
    "parsed-literal",
    "literalinclude",
    "index",
    "note",
    "hint",
    "warning",
    "toctree",
}


def selected_doc_paths(repo_root: str | Path, patterns: Iterable[str] | None = None) -> list[str]:
    root = Path(repo_root)
    selected: set[str] = set()
    for pattern in patterns or ("docs/**/*.rst",):
        for path in root.glob(pattern):
            if path.is_file():
                selected.add(path.relative_to(root).as_posix())
    return sorted(selected)


def parse_rst_document(path: str | Path, *, repo_root: str | Path | None = None, uid_start: int = 1) -> ParsedDocument:
    source = Path(path)
    root = Path(repo_root) if repo_root is not None else None
    source_path = source.relative_to(root).as_posix() if root and source.is_absolute() else source.as_posix()
    text = source.read_text(encoding="utf-8")
    lines = text.splitlines()
    fragments: list[ApprovedFragment] = []
    ignored: list[IgnoredBlock] = []
    sections: list[tuple[int, str]] = []
    paragraph: list[tuple[int, str]] = []
    uid = uid_start
    line_index = 0
    skip_section_level: int | None = None

    def current_section() -> tuple[str, ...]:
        return tuple(title for _, title in sections)

    def flush_paragraph() -> None:
        nonlocal uid
        if not paragraph:
            return
        start = paragraph[0][0]
        end = paragraph[-1][0]
        fragment_text = " ".join(part.strip() for _, part in paragraph).strip()
        paragraph.clear()
        fragments.append(ApprovedFragment(uid, fragment_text, source_path, start, end, current_section()))
        uid += 1

    def add_ignored(start: int, end: int, reason: str) -> None:
        block_text = "\n".join(lines[start - 1 : end])
        ignored.append(IgnoredBlock(source_path, start, end, reason, block_text, current_section()))

    while line_index < len(lines):
        line_no = line_index + 1
        line = lines[line_index]
        heading_level = _heading_level(lines, line_index)
        if heading_level is not None:
            flush_paragraph()
            title = line.strip()
            while sections and sections[-1][0] >= heading_level:
                sections.pop()
            sections.append((heading_level, title))
            if re.search(r"\bexamples?\b|\btutorial\b", title, re.IGNORECASE):
                skip_section_level = heading_level
            elif skip_section_level is not None and heading_level <= skip_section_level:
                skip_section_level = None
            line_index += 2
            continue
        if skip_section_level is not None:
            start = line_no
            while line_index < len(lines):  # pragma: no branch
                next_level = _heading_level(lines, line_index)
                if next_level is not None and next_level <= skip_section_level:
                    break
                line_index += 1
            add_ignored(start, line_index, "section")
            continue
        directive = _DIRECTIVE_RE.match(line)
        if directive and directive.group(1) in _SKIP_DIRECTIVES:
            flush_paragraph()
            start = line_no
            line_index += 1
            while line_index < len(lines) and (not lines[line_index].strip() or _is_indented(lines[line_index])):
                line_index += 1
            add_ignored(start, line_index, f"directive:{directive.group(1)}")
            continue
        if line.rstrip().endswith("::"):
            flush_paragraph()
            start = line_no
            line_index += 1
            while line_index < len(lines) and (not lines[line_index].strip() or _is_indented(lines[line_index])):
                line_index += 1
            add_ignored(start, line_index, "literal-block")
            continue
        stripped = line.strip()
        if not stripped:
            flush_paragraph()
        elif stripped.startswith(".. "):
            flush_paragraph()
            add_ignored(line_no, line_no, "rst-scaffold")
        else:
            paragraph.append((line_no, stripped))
        line_index += 1
    flush_paragraph()
    return ParsedDocument(
        source_path,
        "sha256:" + sha256(text.encode("utf-8")).hexdigest(),
        tuple(fragments),
        tuple(ignored),
    )


def _heading_level(lines: list[str], index: int) -> int | None:
    if index + 1 >= len(lines):
        return None
    title = lines[index].strip()
    underline = lines[index + 1].strip()
    if not title or not underline:
        return None
    if len(set(underline)) == 1 and underline[0] in _HEADING_CHARS and len(underline) >= len(title):
        return "=-~`^\"'".index(underline[0]) + 1
    return None


def _is_indented(line: str) -> bool:
    return line.startswith(" ") or line.startswith("\t")
