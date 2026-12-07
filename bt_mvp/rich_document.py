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
    assets: tuple = ()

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
        evidence = {"source": self.source_identity, "nodes": [asdict(n) for n in self.nodes],
                    "coverage": [asdict(c) for c in self.coverage],
                    "normalizer_version": self.normalizer_version}
        if self.normalizer_version == "rich-v2":
            evidence["assets"] = [asdict(a) for a in self.assets]
        return _sha(_json(evidence))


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
    def __init__(self, page, normalizer_version, assets):
        self.page = page
        self.normalizer_version = normalizer_version
        self.assets = {a.node_id: a for a in assets}
        self.image_ids = set()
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
        if self.normalizer_version == "rich-v2":
            if name == "ac:placeholder" or (name == "span" and semantic_type == "placeholder"):
                return self.make("group", path, attrs=(("inline", True),),
                                 reason="Editor-only placeholder; not published content")
            if name == "ac:structured-macro" and tag.get("ac:name") == "details":
                return self.page_properties(tag, path, depth, payload_depth)
            if name == "ac:structured-macro" and tag.get("ac:name") == "status":
                return self.storage_status(tag, path)
        if self.normalizer_version == "rich-v2" and (
                semantic_type in {"media", "media-single", "mediaSingle", "media-inline"}
                or name == "img"):
            return self.image(tag, path)
        static_macro = None
        if (self.normalizer_version == "rich-v2"
                and extension in {"info", "note", "warning", "tip", "panel", "expand", "code"}):
            static_macro = extension
            extension = None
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
        if self.normalizer_version == "rich-v2" and name in {"ac:task-list", "ac:task"}:
            fields = [c for c in tag.children if isinstance(c, Tag)]
            stray_text = any(isinstance(c, NavigableString) and not isinstance(c, Comment)
                             and c.strip() for c in tag.children)
            if name == "ac:task-list":
                children = self.children(tag, path, depth, payload_depth)
                if stray_text or any(c.name != "ac:task" for c in fields):
                    return self.gap(path, "Unsupported task-list structure", children=children)
                node = self.make("ul", path, children=children)
            else:
                bodies = [(i, c) for i, c in enumerate(tag.children)
                          if isinstance(c, Tag) and c.name == "ac:task-body"]
                children = tuple(n for i, body in bodies for n in self.children(
                    body, (*path, str(i)), depth + 1, payload_depth))
                counts = Counter(c.name for c in fields)
                states = [c for c in fields if c.name == "ac:task-status"]
                if (stray_text or counts["ac:task-status"] != 1 or len(bodies) > 1
                        or any(n not in {"ac:task-body", "ac:task-id", "ac:task-uuid",
                                         "ac:task-status"} or count > 1
                               for n, count in counts.items())
                        or states[0].find()
                        or states[0].get_text(strip=True) not in {"complete", "incomplete"}):
                    return self.gap(path, "Unsupported task structure or state", children=children)
                state = self.make("task", (*path, "state"), attrs=(
                    ("checked", states[0].get_text(strip=True) == "complete"), ("view.task", True)))
                node = self.make("li", path, children=(state, *children))
            unknown = set(tag.attrs) - {"ac:local-id", "local-id"}
            if unknown:
                self.coverage.append(CoverageItem(node.id, "unsupported",
                                                 "Unsupported task attributes: " +
                                                 ", ".join(sorted(unknown)), path))
            return node
        if semantic_type in {"media", "mediaSingle", "mediaGroup", "inlineCard", "blockCard"} or name in {
                "img", "video", "audio", "iframe", "object", "embed"}:
            metadata = [tag.get("data-alt") or tag.get("alt"), tag.get_text(" ", strip=True),
                        tag.get("data-id")]
            label = "; ".join(dict.fromkeys(str(value)[:300] for value in metadata if value))
            return self.gap(path, "Media/embedded content not retrieved" +
                            (": " + label if label else ""), "unavailable")
        if name == "input" and tag.get("type") == "checkbox":
            return self.make("task", path, attrs=(("checked", tag.has_attr("checked")),) +
                             ((("view.task", True),) if self.normalizer_version == "rich-v2" else ()))
        if name == "time" or semantic_type == "date":
            value = tag.get("datetime") or tag.get("data-date")
            try:
                date.fromisoformat(value)
            except (TypeError, ValueError):
                return self.gap(path, "Unsupported date")
            return self.make("date", path, text=tag.get_text() or value,
                             attrs=(("datetime", value),))
        if semantic_type == "status":
            attrs, reasons = (), ()
            if self.normalizer_version == "rich-v2":
                from .rich_presentation import normalize_presentation
                attrs, reasons = normalize_presentation(tag, "status")
            node = self.make("status", path, text=tag.get_text() or tag.get("data-text", ""),
                             attrs=attrs)
            self.coverage.extend(CoverageItem(node.id, "unsupported", r, path) for r in reasons)
            return node
        kind = name if name in _KINDS else _EQUIVALENTS.get(name)
        if self.normalizer_version == "rich-v2" and name in {"colgroup", "col"}:
            kind = name
        if self.normalizer_version == "rich-v2" and semantic_type in {"media-group", "mediaGroup"}:
            kind = "group"
        if static_macro:
            kind = {"expand": "details", "code": "pre"}.get(static_macro, "group")
        if not kind:
            return self.gap(path, "Unsupported element: " + name)
        attrs = []
        consumed = set()
        presentation_reasons = ()
        if self.normalizer_version == "rich-v2":
            from .rich_presentation import normalize_presentation, PRESENTATION_ATTRIBUTES
            presentation, presentation_reasons = normalize_presentation(tag, kind)
            attrs.extend(presentation)
            consumed |= PRESENTATION_ATTRIBUTES
            supported_types = {
                "panel-info", "panel-note", "panel-warning", "panel-success", "panel-error",
                "panel-custom", "nested-expand", "column", "layout-two-equal",
                "layout-two-left-sidebar", "layout-two-right-sidebar", "layout-three-equal",
                "layout-three-with-sidebars", "layout-section", "task-list", "task-item",
            }
            if semantic_type in supported_types:
                consumed |= {"data-type", "data-color", "data-column-rule-style"}
            if static_macro:
                consumed |= {"data-extension-key", "data-macro-name"}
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
        if kind == "col":
            raw = str(tag.get("span", "1"))
            if not re.fullmatch(r"[0-9]{1,4}", raw) or not 1 <= int(raw) <= 1000:
                return self.gap(path, "Unsupported column span")
            attrs.append(("span", int(raw)))
            consumed.add("span")
        if kind == "table" and not self.valid_table(
                tag, max_columns=4096 if self.normalizer_version == "rich-v2" else None,
                allow_column_groups=self.normalizer_version == "rich-v2"):
            return self.gap(path, "Unsupported table geometry")
        children = self.children(tag, path, depth, payload_depth)
        if static_macro in {"expand", "code"}:
            try:
                parameters = json.loads(tag.get("data-parameters", "{}"))
                if not isinstance(parameters, dict):
                    raise ValueError()
            except (TypeError, ValueError):
                return self.gap(path, "Malformed static macro parameters", children=children)
            consumed.add("data-parameters")
            if static_macro == "expand":
                title = parameters.get("title", "Expand")
                if not isinstance(title, str) or not title.strip() or len(title) > 300:
                    return self.gap(path, "Unsupported expand title", children=children)
                summary = self.make("summary", (*path, "title"), text=title)
                children = (summary, *children)
            if static_macro == "code" and "language" in parameters:
                from .rich_presentation import _LANGUAGES
                language = parameters["language"]
                if isinstance(language, str) and language in _LANGUAGES:
                    attrs.append(("view.language", language))
                else:
                    presentation_reasons += ("Unsupported code language",)
            allowed = {"title"} if static_macro == "expand" else {"language"}
            if any(k not in allowed for k in parameters):
                presentation_reasons += ("Unsupported static macro parameters",)
        if kind == "table" and self.normalizer_version == "rich-v2":
            from .rich_presentation import table_column_hints
            children, column_reasons = table_column_hints(children)
            presentation_reasons += column_reasons
        node = self.make(kind, path, attrs=attrs, children=children)
        for reason in presentation_reasons:
            self.coverage.append(CoverageItem(node.id, "unsupported", reason, path))
        if link_limited:
            self.coverage.append(CoverageItem(node.id, "unsupported",
                                             "Unsafe or unsupported link target omitted", path))
        unknown = set(tag.attrs) - _PRESENTATION - consumed
        if unknown:
            self.coverage.append(CoverageItem(node.id, "unsupported",
                                             "Unsupported semantic attributes: " +
                                             ", ".join(sorted(unknown)), path))
        return node

    def storage_status(self, tag, path):
        parameters = {}
        for child in tag.children:
            if isinstance(child, Comment):
                continue
            if isinstance(child, NavigableString) and not child.strip():
                continue
            if (not isinstance(child, Tag) or child.name != "ac:parameter"
                    or set(child.attrs) != {"ac:name"} or child.find()
                    or child["ac:name"] in parameters):
                return self.gap(path, "Unsupported or ambiguous status parameters")
            parameters[child["ac:name"]] = child.get_text()
        title = parameters.get("title", "")
        if not title.strip() or len(title) > 300 or tag.get("ac:schema-version", "1") != "1":
            return self.gap(path, "Missing status title or unsupported status schema")
        attrs = []
        reasons = []
        color = parameters.get("colour", "Grey")
        colors = {"Grey": "neutral", "Purple": "purple", "Blue": "blue",
                  "Red": "red", "Yellow": "yellow", "Green": "green"}
        if color in colors:
            attrs.append(("view.status_color", colors[color]))
        else:
            reasons.append("Unsupported status colour")
        if "subtle" in parameters:
            if parameters["subtle"] in {"true", "false"}:
                attrs.append(("view.status_style",
                              "subtle" if parameters["subtle"] == "true" else "bold"))
            else:
                reasons.append("Unsupported status style")
        if set(parameters) - {"title", "colour", "subtle"}:
            reasons.append("Unsupported status macro parameters")
        if set(tag.attrs) - {"ac:name", "ac:macro-id", "ac:local-id", "ac:schema-version",
                             "local-id", "data-local-id"}:
            reasons.append("Unsupported status wrapper attributes")
        node = self.make("status", path, text=title, attrs=attrs)
        self.coverage.extend(CoverageItem(node.id, "unsupported", reason, path)
                             for reason in reasons)
        return node

    def page_properties(self, tag, path, depth, payload_depth):
        bodies = [(i, child) for i, child in enumerate(tag.children)
                  if isinstance(child, Tag) and child.name == "ac:rich-text-body"]
        if len(bodies) != 1:
            return self.gap(path, "Missing or ambiguous page-properties body")
        index, body = bodies[0]
        children = self.children(body, (*path, str(index)), depth + 1, payload_depth)
        node = self.make("group", path, attrs=(("view.macro", "page-properties"),),
                         children=children)
        reasons = []
        if tag.find("ac:parameter", recursive=False):
            reasons.append("Unsupported page-properties macro parameters; static body only")
        if any((isinstance(c, Tag) and c.name not in {"ac:parameter", "ac:rich-text-body"})
               or (isinstance(c, NavigableString) and not isinstance(c, Comment) and c.strip())
               for c in tag.children):
            reasons.append("Unsupported page-properties wrapper content; static body only")
        known = {"ac:name", "ac:macro-id", "ac:local-id", "ac:schema-version",
                 "local-id", "data-local-id"}
        if set(tag.attrs) - known or body.attrs:
            reasons.append("Unsupported page-properties wrapper attributes")
        if tag.get("ac:schema-version", "1") != "1":
            reasons.append("Unsupported page-properties schema version; static body only")
        self.coverage.extend(CoverageItem(node.id, "unsupported", reason, path)
                             for reason in reasons)
        return node

    def image(self, tag, path):
        from .rich_media import IMAGE_DISCLOSURE
        from .rich_presentation import normalize_presentation
        leaf = tag
        if tag.get("data-type") in {"media-single", "mediaSingle"}:
            candidates = tag.find_all(attrs={"data-type": "media"})
            if len(candidates) != 1:
                return self.gap(path, "Ambiguous image wrapper", "unavailable")
            leaf = candidates[0]
        file_id = str(leaf.get("data-media-id") or leaf.get("data-id") or "")[:300]
        alt = str(leaf.get("data-alt") or leaf.get("alt") or "")[:1000]
        caption_node = tag.find("figcaption")
        caption = (caption_node.get_text(" ", strip=True) if caption_node else "")[:1000]
        inline = (tag.name == "span" or tag.get("data-type") == "media-inline"
                  or tag.find_parent("p") is not None)
        node_id = "r-" + _sha(self.identity + _json(path))[:24]
        self.image_ids.add(node_id)
        asset = self.assets.get(node_id)
        if asset and asset.source_binding != "current-at-import":
            raise ValueError("Historical image binding is not established by this export")
        if asset and (asset.source_file_id != file_id or asset.alt != alt or asset.caption != caption):
            raise ValueError("Image manifest source mismatch")
        status = asset.status if asset else "unavailable"
        reason = asset.reason if asset else "Image not retrieved"
        label = "Image" + (": " + "; ".join(v for v in (alt, caption, file_id) if v) if
                           any((alt, caption, file_id)) else "")
        label += ". " + reason
        if IMAGE_DISCLOSURE not in label:
            label += ". " + IMAGE_DISCLOSURE
        attrs = [("source_file_id", file_id), ("alt", alt), ("caption", caption),
                 ("inline", inline), ("status", status)]
        if asset and asset.status == "verified":
            attrs.extend((("asset_id", asset.asset_id), ("mime_type", asset.mime_type),
                          ("width", asset.width), ("height", asset.height),
                          ("source_binding", asset.source_binding)))
        presentation, reasons = normalize_presentation(tag, "image")
        # Native media dimensions describe the raster, not its owning figure.
        if tag is leaf:
            presentation = tuple((k, v) for k, v in presentation if not k.startswith("view.width"))
        attrs.extend(presentation)
        node = self.make("image", path, text=label, attrs=attrs,
                         classification="represented" if status == "verified" else "unavailable",
                         reason=reason)
        self.coverage.extend(CoverageItem(node.id, "unsupported", r, path) for r in reasons)
        return node

    @staticmethod
    def valid_table(table, *, max_columns=None, allow_column_groups=False):
        groups = [child.name for child in table.children if isinstance(child, Tag)]
        if allow_column_groups:
            column_groups = list(table.find_all("colgroup", recursive=False))
            if groups[:len(column_groups)] != ["colgroup"] * len(column_groups):
                return False
            groups = [g for g in groups if g != "colgroup"]
            columns = 0
            for group in column_groups:
                if group.has_attr("span") or not group.find("col", recursive=False):
                    return False
                for column in group.find_all("col", recursive=False):
                    raw = str(column.get("span", "1"))
                    if not re.fullmatch(r"[0-9]{1,4}", raw) or not 1 <= int(raw) <= 1000:
                        return False
                    columns += int(raw)
                    if max_columns is not None and columns > max_columns:
                        return False
        if (groups.count("thead") > 1 or ("thead" in groups and groups[0] != "thead")
                or ("tr" in groups and "tbody" in groups)):
            return False
        grammar = {"table": {"thead", "tbody", "tr"},
                   "thead": {"tr"}, "tbody": {"tr"},
                   "tr": {"th", "td"}}
        if allow_column_groups:
            grammar.update(colgroup={"col"}, col=set())
            grammar["table"].add("colgroup")
        for parent in [table, *table.find_all(list(grammar)[1:])]:
            for child in parent.children:
                if isinstance(child, Comment):
                    continue
                if isinstance(child, NavigableString):
                    if child.strip(" \t\r\n\f"):
                        return False
                elif child.name not in grammar[parent.name]:
                    return False
        if any(not _Normalizer.valid_table(nested, max_columns=max_columns,
                                          allow_column_groups=allow_column_groups)
               for nested in table.find_all("table")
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
                if max_columns is not None and end > max_columns:
                    return False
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


def normalize_rich_page(page: ConfluenceRichPage, *, normalizer_version="rich-v2",
                        assets=()) -> RichDocument:
    if normalizer_version not in {"rich-v1", "rich-v2"}:
        raise ValueError("Unsupported rich document decoder")
    if normalizer_version == "rich-v1" and assets:
        raise ValueError("Version one cannot contain assets")
    if normalizer_version == "rich-v2":
        from .rich_media import validate_asset_manifest
        validate_asset_manifest(assets)
    normalizer = _Normalizer(page, normalizer_version, assets)
    if normalizer.bytes > 1_048_576:
        raise ValueError("Rich HTML resource limit exceeded")
    nodes = normalizer.parse(page.body_html)
    if set(normalizer.assets) - normalizer.image_ids:
        raise ValueError("Image manifest contains foreign references")
    return RichDocument(page, nodes, tuple(normalizer.coverage), normalizer_version, tuple(assets))


def rich_document_to_store(document: RichDocument) -> dict:
    source = asdict(document.source)
    source["retrieved_at"] = document.source.retrieved_at.isoformat()
    result = {"source": source, "source_sha256": document.source.source_sha256,
            "normalizer_version": document.normalizer_version,
            "nodes": [asdict(n) for n in document.nodes],
            "coverage": [asdict(c) for c in document.coverage], "digest": document.digest}
    if document.normalizer_version == "rich-v2":
        result["assets"] = [asdict(a) for a in document.assets]
    return result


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


def rich_document_from_store(payload: dict, *, asset_root=None) -> RichDocument:
    from .rich_rendering import validate_rich_document
    try:
        if payload["normalizer_version"] not in {"rich-v1", "rich-v2"}:
            raise ValueError("Unsupported rich document decoder")
        raw = dict(payload["source"])
        raw["retrieved_at"] = datetime.fromisoformat(raw["retrieved_at"])
        raw["lost_features"] = tuple(raw["lost_features"])
        source = ConfluenceRichPage(**raw)
        _validate_source(source)
        assets = ()
        if payload["normalizer_version"] == "rich-v2":
            from .rich_media import RichAsset
            assets = tuple(RichAsset(**a) for a in payload["assets"])
        document = normalize_rich_page(source, normalizer_version=payload["normalizer_version"],
                                       assets=assets)
        validate_rich_document(document)
        if any(a.status == "verified" for a in assets):
            from .rich_media import verify_assets
            if asset_root is None:
                raise ValueError("Verified images require an owned asset root")
            verify_assets(assets, asset_root)
        if _json(payload) != _json(rich_document_to_store(document)):
            raise ValueError("Stored rich evidence mismatch")
        return document
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Invalid rich source store") from None
