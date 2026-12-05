from dataclasses import asdict, dataclass
from collections import Counter
from datetime import date, datetime
from functools import cached_property
from html.parser import HTMLParser
import hashlib
import json
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from .confluence import ConfluenceRichPage


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RichNode:
    id: str
    kind: str
    text: str
    attrs: tuple
    children: tuple
    source_path: tuple[str, ...]


@dataclass(frozen=True)
class CoverageItem:
    node_id: str
    classification: str
    reason: str
    source_path: tuple[str, ...]


@dataclass(frozen=True)
class RichDocument:
    source: ConfluenceRichPage
    nodes: tuple[RichNode, ...]
    coverage: tuple[CoverageItem, ...]
    normalizer_version: str = "rich-v1"

    kind = "rich"
    version = 1

    @cached_property
    def sections(self):
        from .rich_rendering import rich_sections
        return rich_sections(self)

    @property
    def source_identity(self):
        return {"url": self.source.source_url, "page_id": self.source.page_id,
                "version": self.source.version, "sha256": self.source.source_sha256}

    @cached_property
    def digest(self):
        return _sha(_json({"source": self.source_identity, "nodes": [asdict(n) for n in self.nodes],
                          "coverage": [asdict(c) for c in self.coverage],
                          "normalizer_version": self.normalizer_version}))


_KINDS = set(("p h1 h2 h3 h4 h5 h6 ul ol li blockquote pre code hr br strong em s u "
              "sub sup a table thead tbody tr th td details summary").split())
_EQUIVALENTS = {"b": "strong", "i": "em", "del": "s", "strike": "s",
                 "div": "group", "span": "group", "section": "group"}
_PRESENTATION = {"class", "style", "id", "data-local-id", "data-layout", "width", "height",
                 "align", "valign", "colwidth", "data-colwidth"}


class _PayloadSyntax(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.valid = True

    def handle_starttag(self, tag, attrs):
        if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input",
                       "link", "meta", "param", "source", "track", "wbr"}:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.valid = False


class _Normalizer:
    def __init__(self, page):
        self.page = page
        self.identity = _json([page.source_url, page.page_id, page.version, page.source_sha256])
        self.bytes = len(page.body_html.encode("utf-8"))
        self.count = 0
        self.coverage = []

    def make(self, kind, path, text="", attrs=(), children=(), classification="represented",
             reason="Supported read-only content"):
        text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
        self.count += 1
        if self.count > 20_000:
            raise ValueError("Rich node resource limit exceeded")
        node_id = "r-" + _sha(self.identity + _json(path))[:24]
        self.coverage.append(CoverageItem(node_id, classification, reason, path))
        return RichNode(node_id, kind, text, tuple(sorted(attrs)), tuple(children), path)

    def gap(self, path, reason, classification="unsupported", children=()):
        return self.make("placeholder", path, "[" + reason + "]", children=children,
                         classification=classification, reason=reason)

    def parse(self, body, path=(), depth=0, payload_depth=0):
        soup = BeautifulSoup(body, "html.parser")
        stack = [(child, depth + 1) for child in soup.children if isinstance(child, Tag)]
        while stack:
            element, level = stack.pop()
            if level > 64:
                raise ValueError("Rich structural depth limit exceeded")
            stack.extend((child, level + 1) for child in element.children if isinstance(child, Tag))
        return self.children(soup, path, depth, payload_depth)

    def children(self, element, path, depth, payload_depth):
        result = []
        for i, child in enumerate(element.children):
            child_path = (*path, str(i))
            if isinstance(child, Comment):
                continue
            if isinstance(child, NavigableString):
                text = str(child).replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
                result.append(self.make("text", child_path, text=text))
            elif isinstance(child, Tag):
                result.append(self.element(child, child_path, depth + 1, payload_depth))
        return tuple(result)

    def element(self, tag, path, depth, payload_depth):
        if depth > 64:
            raise ValueError("Rich structural depth limit exceeded")
        name = tag.name.lower()
        extension = tag.get("data-extension-key") or tag.get("data-macro-name")
        semantic_type = tag.get("data-type")
        if extension:
            if extension in {"legacy-content", "nested-table"}:
                try:
                    parameters = json.loads(tag.get("data-parameters", ""))
                    payload = parameters.get("cxhtml") if isinstance(parameters, dict) else None
                    if not isinstance(payload, str) or not payload.strip():
                        raise ValueError()
                except (ValueError, TypeError):
                    return self.gap(path, "Malformed or missing migration cxhtml")
                if payload_depth >= 8:
                    raise ValueError("Rich embedded payload depth limit exceeded")
                self.bytes += len(payload.encode("utf-8"))
                if self.bytes > 2_097_152:
                    raise ValueError("Rich decoded input resource limit exceeded")
                syntax = _PayloadSyntax()
                syntax.feed(payload)
                syntax.close()
                if not syntax.valid or syntax.stack:
                    return self.gap(path, "Malformed migration cxhtml markup")
                payload_path = (*path, "cxhtml:" + _sha(payload))
                children = self.parse(payload, payload_path, depth, payload_depth + 1)
                node = self.make("group", path, children=children)
                if any(k != "cxhtml" for k in parameters):
                    self.coverage.append(CoverageItem(
                        node.id, "opaque", "Alternate payload representation retained privately; "
                        "equivalence not established", path))
                if any(isinstance(c, Tag) or
                       (isinstance(c, NavigableString) and not isinstance(c, Comment) and c.strip())
                       for c in tag.children):
                    self.coverage.append(CoverageItem(
                        node.id, "opaque", "Alternate migration wrapper children retained privately; "
                        "not combined with cxhtml", path))
                return node
            children = self.children(tag, path, depth, payload_depth)
            return self.gap(path, "Opaque macro: " + str(extension)[:100], "opaque", children)
        if semantic_type in {"media", "mediaSingle", "mediaGroup", "inlineCard", "blockCard"} or name in {
                "img", "video", "audio", "iframe", "object", "embed"}:
            metadata = [tag.get("data-alt") or tag.get("alt"), tag.get_text(" ", strip=True),
                        tag.get("data-id")]
            label = "; ".join(dict.fromkeys(str(value)[:300] for value in metadata if value))
            return self.gap(path, "Media/embedded content not retrieved" +
                            (": " + label if label else ""), "unavailable")
        if name == "input" and tag.get("type") == "checkbox":
            return self.make("task", path, attrs=(("checked", tag.has_attr("checked")),))
        if name == "time" or semantic_type == "date":
            value = tag.get("datetime") or tag.get("data-date")
            try:
                date.fromisoformat(value)
            except (TypeError, ValueError):
                return self.gap(path, "Unsupported date")
            return self.make("date", path, text=tag.get_text() or value,
                             attrs=(("datetime", value),))
        if semantic_type == "status":
            return self.make("status", path, text=tag.get_text() or tag.get("data-text", ""))
        kind = name if name in _KINDS else _EQUIVALENTS.get(name)
        if not kind:
            return self.gap(path, "Unsupported element: " + name)
        attrs = []
        consumed = set()
        if name == "span":
            attrs.append(("inline", True))
        link_limited = False
        if kind == "a":
            href = tag.get("href", "")
            try:
                safe = (isinstance(href, str)
                        and urlsplit(href).scheme.lower() in {"http", "https", "mailto"}
                        and not any(ord(c) < 32 for c in href))
            except ValueError:
                safe = False
            if safe:
                attrs.append(("href", href))
            else:
                link_limited = True
            if tag.get("title"):
                attrs.append(("title", str(tag["title"])))
            consumed |= {"href", "title"}
        if kind == "ol" and tag.has_attr("start"):
            try:
                attrs.append(("start", int(tag["start"])))
            except (ValueError, TypeError):
                return self.gap(path, "Unsupported ordered-list start")
            consumed.add("start")
        if kind in {"td", "th"}:
            for key in ("colspan", "rowspan"):
                value = str(tag.get(key, "1"))
                if not re.fullmatch(r"[0-9]{1,4}", value) or not 1 <= int(value) <= 1000:
                    return self.gap(path, "Unsupported table span")
                attrs.append((key, int(value)))
            if tag.get("scope") in {"row", "col", "rowgroup", "colgroup"}:
                attrs.append(("scope", tag["scope"]))
            consumed |= {"colspan", "rowspan", "scope"}
        if kind == "table" and not self.valid_table(tag):
            return self.gap(path, "Unsupported table geometry")
        children = self.children(tag, path, depth, payload_depth)
        node = self.make(kind, path, attrs=attrs, children=children)
        if link_limited:
            self.coverage.append(CoverageItem(node.id, "unsupported",
                                             "Unsafe or unsupported link target omitted", path))
        unknown = set(tag.attrs) - _PRESENTATION - consumed
        if unknown:
            self.coverage.append(CoverageItem(node.id, "unsupported",
                                             "Unsupported semantic attributes: " +
                                             ", ".join(sorted(unknown)), path))
        return node

    @staticmethod
    def valid_table(table):
        groups = [child.name for child in table.children if isinstance(child, Tag)]
        if (groups.count("thead") > 1 or ("thead" in groups and groups[0] != "thead")
                or ("tr" in groups and "tbody" in groups)):
            return False
        grammar = {"table": {"thead", "tbody", "tr"},
                   "thead": {"tr"}, "tbody": {"tr"},
                   "tr": {"th", "td"}}
        for parent in [table, *table.find_all(["thead", "tbody", "tr"])]:
            for child in parent.children:
                if isinstance(child, Comment):
                    continue
                if isinstance(child, NavigableString):
                    if child.strip(" \t\r\n\f"):
                        return False
                elif child.name not in grammar[parent.name]:
                    return False
        if any(not _Normalizer.valid_table(nested) for nested in table.find_all("table")
               if nested.find_parent("table") is table):
            return False
        rows = [r for r in table.find_all("tr") if r.find_parent("table") is table]
        if not rows:
            return False
        remaining = Counter(id(row.parent) for row in rows)
        active = []
        width = None
        for row_index, row in enumerate(rows):
            active = [(a, b, end) for a, b, end in active if end > row_index]
            cursor = 0
            interval = 0
            pending = []
            extent = max((b for _, b, _ in active), default=0)
            for cell in row.find_all(["td", "th"], recursive=False):
                spans = []
                for key in ("colspan", "rowspan"):
                    raw = str(cell.get(key, "1"))
                    if not re.fullmatch(r"[0-9]{1,4}", raw) or not 1 <= int(raw) <= 1000:
                        return False
                    spans.append(int(raw))
                colspan, rowspan = spans
                while interval < len(active):
                    start, stop, _ = active[interval]
                    if stop <= cursor:
                        interval += 1
                    elif start <= cursor:
                        cursor = stop
                        interval += 1
                    else:
                        break
                end = cursor + colspan
                if interval < len(active) and active[interval][0] < end:
                    return False
                if rowspan > remaining[id(row.parent)]:
                    return False
                if rowspan > 1:
                    pending.append((cursor, end, row_index + rowspan))
                cursor = end
                extent = max(extent, end)
            if width is None:
                width = extent
            if extent > width or not extent:
                return False
            remaining[id(row.parent)] -= 1
            active = sorted([*active, *pending])
        return True


def normalize_rich_page(page: ConfluenceRichPage) -> RichDocument:
    normalizer = _Normalizer(page)
    if normalizer.bytes > 1_048_576:
        raise ValueError("Rich HTML resource limit exceeded")
    nodes = normalizer.parse(page.body_html)
    return RichDocument(page, nodes, tuple(normalizer.coverage))


def rich_document_to_store(document: RichDocument) -> dict:
    source = asdict(document.source)
    source["retrieved_at"] = document.source.retrieved_at.isoformat()
    return {"source": source, "source_sha256": document.source.source_sha256,
            "normalizer_version": document.normalizer_version,
            "nodes": [asdict(n) for n in document.nodes],
            "coverage": [asdict(c) for c in document.coverage], "digest": document.digest}


def _validate_source(source):
    from .confluence import _validate_page_url, _page_id_from_url, ConfluenceReadError
    try:
        if (not isinstance(source, ConfluenceRichPage)
                or _page_id_from_url(_validate_page_url(source.source_url)) != source.page_id
                or source.content_type != "page" or not source.version.isascii()
                or not source.version.isdigit() or len(source.version) > 20
                or int(source.version) < 1 or source.retrieved_at.tzinfo is None
                or source.adapter_id != "twg:confluence-content-get:html-v1"
                or type(source.lossy_conversion) not in (bool, type(None))
                or not isinstance(source.title, str) or not source.title.strip()
                or not isinstance(source.body_html, str)
                or not isinstance(source.lost_features, tuple)
                or any(not isinstance(f, str) or not f.strip() for f in source.lost_features)):
            raise ValueError("Invalid rich source identity")
    except (AttributeError, TypeError, ConfluenceReadError):
        raise ValueError("Invalid rich source identity") from None


def rich_document_from_store(payload: dict) -> RichDocument:
    from .rich_rendering import validate_rich_document
    try:
        if payload["normalizer_version"] != "rich-v1":
            raise ValueError("Unsupported rich document decoder")
        raw = dict(payload["source"])
        raw["retrieved_at"] = datetime.fromisoformat(raw["retrieved_at"])
        raw["lost_features"] = tuple(raw["lost_features"])
        source = ConfluenceRichPage(**raw)
        _validate_source(source)
        document = normalize_rich_page(source)
        validate_rich_document(document)
        if _json(payload) != _json(rich_document_to_store(document)):
            raise ValueError("Stored rich evidence mismatch")
        return document
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Invalid rich source store") from None
