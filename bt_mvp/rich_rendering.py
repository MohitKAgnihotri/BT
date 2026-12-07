"""Safe projections of normalized rich evidence, never native HTML."""
from dataclasses import asdict
from html import escape
import json

from .rich_document import _sha, _json


def _node_projection(node):
    child_pairs = [_node_projection(n) for n in node.children]
    children_html = "".join(pair[0] for pair in child_pairs)
    children_text = "".join(pair[1] for pair in child_pairs)
    text = node.text
    if node.kind == "task":
        text = "[checked]" if dict(node.attrs)["checked"] else "[unchecked]"
    content = escape(text) + children_html
    plain = text + children_text
    if node.kind == "text":
        return content, plain
    if node.kind in {"colgroup", "col"}:
        return children_html, children_text
    if node.kind == "image":
        from .rich_presentation import presentation_html
        data = dict(node.attrs)
        tag = "span" if data["inline"] else "figure"
        classes, style = presentation_html(node.attrs)
        attrs = (f' class="rich-image {escape(classes, quote=True)}"'
                 f' style="{escape(style, quote=True)}"')
        image = ""
        if data["status"] == "verified":
            image = (f'<img data-asset-id="{escape(data["asset_id"], quote=True)}"'
                     f' alt="{escape(data["alt"], quote=True)}"'
                     f' width="{data["width"]}" height="{data["height"]}">')
        return f"<{tag}{attrs}>{image}<span>{escape(text)}</span></{tag}>", text
    tag = {"group": "div", "placeholder": "div", "status": "span", "date": "time",
           "task": "span"}.get(node.kind, node.kind)
    if node.kind == "group" and dict(node.attrs).get("inline"):
        tag = "span"
    attrs = "".join(f' {escape(key)}="{escape(str(value), quote=True)}"'
                    for key, value in node.attrs if key not in {"checked", "inline"}
                    and not key.startswith("view."))
    from .rich_presentation import presentation_html
    classes, style = presentation_html(node.attrs)
    if classes:
        attrs += f' class="{escape(classes, quote=True)}"'
    if style:
        attrs += f' style="{escape(style, quote=True)}"'
    if node.kind == "task" and dict(node.attrs).get("view.task"):
        attrs += (' role="checkbox" aria-disabled="true" aria-checked="' +
                  ("true" if dict(node.attrs)["checked"] else "false") + '"')
    if tag == "details":
        attrs += " open"
    if tag == "pre":
        content = "<span></span>" + content
    if tag == "table":
        from .rich_presentation import table_widths, _number
        widths, conflict, extent = table_widths(node.children)
        if (widths or any(n.kind == "colgroup" for n in node.children)) and not conflict:
            columns = "".join(
                '<col style="width:' +
                _number(widths[i][1], 100 if widths[i][0] == "%" else 4096) + widths[i][0] + '">'
                if i in widths else "<col>" for i in range(extent))
            content = "<colgroup>" + columns + "</colgroup>" + content
    if tag in {"br", "hr"}:
        return f"<{tag}{attrs}>", ""
    return f"<{tag}{attrs}>{content}</{tag}>", plain


def _section_groups(document):
    groups = []
    current = []
    for node in document.nodes:
        if node.kind in {"h1", "h2", "h3", "h4", "h5", "h6"} and current:
            groups.append(current)
            current = []
        current.append(node)
    if current:
        groups.append(current)
    return groups


def rich_sections(document):
    from .document import Section
    sections = []
    offset = 0
    path = []
    for order, nodes in enumerate(_section_groups(document)):
        text = "".join(_node_projection(n)[1] for n in nodes)
        first = nodes[0]
        if first.kind.startswith("h") and first.kind[1:].isdigit():
            level = int(first.kind[1:])
            heading = _node_projection(first)[1]
            path = [(l, h) for l, h in path if l < level] + [(level, heading)]
        else:
            heading = "Preamble"
        digest = _sha(document.digest + _json([n.id for n in nodes]) + text)
        sections.append(Section("s-" + first.id, heading, tuple(h for _, h in path),
                                order, offset, offset + len(text), digest, text))
        offset += len(text)
    return tuple(sections)


def render_rich_document(document):
    return [{"section_id": section.id, "order": section.order,
             "html": "".join(_node_projection(n)[0] for n in nodes), "text": section.text,
             **({"format": "rich-v2"} if document.normalizer_version == "rich-v2" else {})}
            for section, nodes in zip(rich_sections(document), _section_groups(document))]


def rich_model_evidence(document):
    evidence = {
        "format": document.normalizer_version, "digest": document.digest,
        "source": {**document.source_identity, "title": document.source.title,
                   "fidelity": document.source.lossy_conversion,
                   "lost_features": document.source.lost_features},
        "sections": [{"id": s.id, "heading": s.heading, "digest": s.digest}
                     for s in document.sections],
        "nodes": [asdict(n) for n in document.nodes],
        "coverage": [asdict(c) for c in document.coverage],
    }
    if document.normalizer_version == "rich-v2":
        evidence["assets"] = [asdict(a) for a in document.assets]
        reasons = {}
        for item in evidence["coverage"]:
            reason = item.pop("reason")
            item["reason_ref"] = reasons.setdefault(reason, len(reasons))
        evidence["coverage_reason_table"] = list(reasons)
        evidence["coverage_encoding"] = "reason-ref-v1"
    if len(_json(evidence).encode("utf-8")) > 524_288:
        raise ValueError("Rich model document resource limit exceeded")
    return evidence


def rich_report_content(document):
    def record(node):
        return {"kind": {"tr": "row", "td": "cell", "th": "header cell"}.get(node.kind, node.kind),
                "id": node.id, "text": _node_projection(node)[1] if not node.children else node.text,
                "attributes": " ".join(f"{k}={v}" for k, v in node.attrs),
                "children": [record(n) for n in node.children]}
    payload = {"scope": "Read-only rich review; media and opaque content not reviewed",
               "source": document.source_identity, "fidelity": document.source.lossy_conversion,
               "native_warnings": document.source.lost_features,
               "content": [record(n) for n in document.nodes],
               "coverage": [asdict(c) for c in document.coverage]}
    inert = json.dumps(payload, ensure_ascii=False, indent=2)
    for character, replacement in (("<", "\\u003c"), (">", "\\u003e"), ("`", "\\u0060")):
        inert = inert.replace(character, replacement)
    return "## Read-only rich source and coverage\n\n```json\n" + inert + "\n```\n"


def validate_rich_document(document):
    from .rich_document import RichDocument, normalize_rich_page, _validate_source
    if (not isinstance(document, RichDocument)
            or document.normalizer_version not in {"rich-v1", "rich-v2"}):
        raise ValueError("Unsupported rich document decoder")
    _validate_source(document.source)
    if document != normalize_rich_page(document.source,
                                       normalizer_version=document.normalizer_version,
                                       assets=document.assets):
        raise ValueError("Rich document normalized evidence mismatch")
    text = "".join(s.text for s in document.sections)
    if len(text) > 40_000:
        raise ValueError("Rich review text exceeds 40000-character limit")
    def represented(nodes):
        return any((n.kind in {"text", "date", "status"} and n.text.strip())
                   or (n.kind == "image" and
                       (dict(n.attrs).get("alt") or dict(n.attrs).get("caption")))
                   or n.kind == "task" or represented(n.children) for n in nodes)
    if not represented(document.nodes):
        raise ValueError("Rich page has no represented evidence")
    rich_model_evidence(document)
