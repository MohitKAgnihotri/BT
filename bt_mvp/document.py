"""Version-bound source sections and exact rendered-text anchors."""
from collections import Counter
from dataclasses import dataclass
import hashlib
from uuid import uuid4

from markdown_it import MarkdownIt

from bt_mvp.rendering import render_fragment


@dataclass(frozen=True)
class Section:
    id: str
    heading: str
    path: tuple[str, ...]
    order: int
    start: int
    end: int
    digest: str
    text: str


@dataclass(frozen=True)
class Document:
    version: int
    markdown: str
    sections: list[Section]


@dataclass(frozen=True)
class Anchor:
    version: int
    section_id: str | None
    section_digest: str | None
    quote: str | None = None
    start: int | None = None
    end: int | None = None
    prefix: str = ""
    suffix: str = ""


def parse_document(markdown: str, version: int, previous: Document | None = None) -> Document:
    markdown = markdown.replace("\r\n", "\n")
    lines = markdown.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    tokens = MarkdownIt("commonmark").parse(markdown)
    boundaries = []
    path = []
    for index, token in enumerate(tokens):
        if token.type != "heading_open" or token.level != 0:
            continue
        level = int(token.tag[1])
        heading = tokens[index + 1].content
        path = [entry for entry in path if entry[0] < level] + [(level, heading)]
        boundaries.append((offsets[token.map[0]], heading, tuple(h for _, h in path)))
    if not boundaries or boundaries[0][0] > 0:
        boundaries.insert(0, (0, "Preamble", ()))
    old = previous.sections if previous else []
    old_digests = Counter(s.digest for s in old)
    old_paths = Counter(s.path for s in old)
    raw = []
    for order, (start, heading, section_path) in enumerate(boundaries):
        end = boundaries[order + 1][0] if order + 1 < len(boundaries) else len(markdown)
        digest = hashlib.sha256(markdown[start:end].encode("utf-8")).hexdigest()
        raw.append((heading, section_path, start, end, digest))
    new_digests = Counter(s[4] for s in raw)
    new_paths = Counter(s[1] for s in raw)
    matches = {}
    claimed = set()
    for order, (_, _, _, _, digest) in enumerate(raw):
        if old_digests[digest] == new_digests[digest] == 1:
            candidate = next(s for s in old if s.digest == digest)
            if candidate.id not in claimed:
                matches[order] = candidate
                claimed.add(candidate.id)
    sections = []
    for order, (heading, section_path, start, end, digest) in enumerate(raw):
        candidate = matches.get(order)
        if candidate is None and old_paths[section_path] == new_paths[section_path] == 1:
            path_match = next(s for s in old if s.path == section_path)
            if path_match.id not in claimed:
                candidate = path_match
                claimed.add(candidate.id)
        sections.append(Section(candidate.id if candidate else uuid4().hex,
                                heading, section_path, order, start, end, digest,
                                render_fragment(markdown[start:end])[1]))
    return Document(version, markdown, sections)


def validate_anchor(document: Document, payload: dict) -> Anchor:
    if not isinstance(payload, dict):
        raise ValueError("anchor must be an object")
    if payload.get("version", document.version) != document.version:
        raise ValueError("selection is from an old spec version")
    section_id = payload.get("section_id")
    if section_id is None:
        if payload.get("quote") is not None:
            raise ValueError("a quote requires a section")
        return Anchor(document.version, None, None)
    section = next((s for s in document.sections if s.id == section_id), None)
    if section is None:
        raise ValueError("unknown section")
    if payload.get("section_digest", section.digest) != section.digest:
        raise ValueError("section has changed")
    quote = payload.get("quote")
    if quote is None:
        return Anchor(document.version, section.id, section.digest)
    start, end = payload.get("start"), payload.get("end")
    if (not isinstance(quote, str) or not quote or type(start) is not int
            or type(end) is not int or not 0 <= start < end <= len(section.text)
            or section.text[start:end] != quote):
        raise ValueError("selected quote does not match the section")
    return Anchor(document.version, section.id, section.digest, quote, start, end,
                  section.text[max(0, start - 32):start], section.text[end:end + 32])


def anchor_state(anchor: Anchor, document: Document) -> str:
    if anchor.section_id is None:
        return "current"
    return "current" if any(s.id == anchor.section_id and s.digest == anchor.section_digest
                            for s in document.sections) else "outdated"


def replace_section(document: Document, section_id: str, expected_digest: str,
                    replacement: str) -> str:
    section = next((s for s in document.sections if s.id == section_id), None)
    if section is None or section.digest != expected_digest:
        raise ValueError("suggestion target has changed")
    if not isinstance(replacement, str) or not replacement.strip():
        raise ValueError("replacement section cannot be empty")
    replacement = replacement.replace("\r\n", "\n")
    parsed = parse_document(replacement, document.version)
    if len(parsed.sections) != 1 or bool(parsed.sections[0].path) != bool(section.path):
        raise ValueError("a suggestion must replace exactly one section")
    if section.end < len(document.markdown) and not replacement.endswith("\n"):
        replacement += "\n"
    updated = document.markdown[:section.start] + replacement + document.markdown[section.end:]
    if len(updated) > 40000:
        raise ValueError("spec exceeds the 40000-character limit")
    return updated
