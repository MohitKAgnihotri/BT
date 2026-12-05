"""Bounded source presentation, projected only through application-owned CSS."""
from decimal import Decimal
from dataclasses import replace
import re


_PALETTE = {
    "black": "#000000", "white": "#ffffff", "red": "#ff0000",
    "green": "#008000", "blue": "#0000ff", "yellow": "#ffff00",
    "gray": "#808080", "grey": "#808080", "orange": "#ffa500",
    "purple": "#800080", "teal": "#008080",
}
PRESENTATION_ATTRIBUTES = {
    "style", "width", "align", "valign", "colwidth", "data-colwidth",
    "data-background", "data-valign", "data-width", "data-layout",
    "data-table-width", "data-highlight-colour",
}
_LAYOUTS = {"default", "center", "wide", "full-width", "align-start", "align-end"}
_PANELS = {"info", "note", "warning", "tip", "panel", "success", "error", "custom"}
_COLUMN_PRESETS = {
    "layout-two-equal": ("1", "1"), "layout-two-left-sidebar": ("1", "2"),
    "layout-two-right-sidebar": ("2", "1"), "layout-three-equal": ("1", "1", "1"),
    "layout-three-with-sidebars": ("1", "2", "1"),
}
_LANGUAGES = {"python", "javascript", "typescript", "java", "c", "cpp", "csharp",
              "bash", "shell", "json", "xml", "html", "css", "sql", "yaml",
              "text", "plain", "go", "rust", "diff", "markdown"}


def _number(value, maximum):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError()
    number = Decimal(value)
    if not 0 < number <= maximum:
        raise ValueError()
    return format(number.normalize(), "f")


def _color(value):
    value = value.lower()
    if value in _PALETTE:
        return _PALETTE[value]
    if re.fullmatch(r"#[0-9a-f]{3}", value):
        return "#" + "".join(c * 2 for c in value[1:])
    if re.fullmatch(r"#[0-9a-f]{6}", value):
        return value
    raise ValueError()


def normalize_presentation(tag, kind):
    values = {}
    rejected = set()
    reasons = []
    if kind != "code" and tag.get("class"):
        reasons.append("Unsupported source presentation classes omitted")

    def reject(key):
        values.pop(key, None)
        rejected.add(key)
        reasons.append("Unsupported or conflicting presentation: " + key)

    def put(key, value):
        if key in rejected:
            return
        if key in values and values[key] != value:
            reject(key)
        else:
            values[key] = value

    def width(raw, unitless=False):
        match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)(px|%)?", str(raw).strip())
        if not match or (not match[2] and not unitless):
            raise ValueError()
        unit = match[2] or "px"
        put("width", (unit, _number(match[1], 100 if unit == "%" else 4096)))

    for key in ("width", "data-width", "data-table-width"):
        if tag.has_attr(key):
            try:
                if key == "data-width" and tag.get("data-type") == "column":
                    continue
                raw = str(tag[key])
                if key == "data-width" and kind == "image":
                    width_type = tag.get("data-width-type", "pixel")
                    if width_type not in {"pixel", "percentage"}:
                        raise ValueError()
                    if width_type == "percentage":
                        raw += "%"
                width(raw, unitless=True)
            except ValueError:
                reject("width")
    for source, target, allowed in (
        ("align", "align", {"left", "center", "right", "justify"}),
        ("valign", "valign", {"top", "middle", "bottom"}),
        ("data-valign", "valign", {"top", "middle", "bottom"}),
    ):
        if tag.has_attr(source):
            raw = str(tag[source]).strip().lower()
            if raw in allowed:
                put(target, raw)
            else:
                reject(target)
    for source in ("data-background", "data-highlight-colour"):
        if tag.has_attr(source):
            try:
                put("background", _color(str(tag[source]).strip()))
            except ValueError:
                reject("background")
    if tag.has_attr("data-layout"):
        raw = str(tag["data-layout"])
        if kind == "table" and raw in _LAYOUTS:
            put("layout", raw)
        elif kind == "image" and raw in {"center", "align-start", "align-end"}:
            put("image_layout", raw)
        else:
            reject("layout")
    for source in ("colwidth", "data-colwidth"):
        if tag.has_attr(source):
            try:
                raw = str(tag[source]).split(",")
                if kind not in {"td", "th"} or len(raw) != int(tag.get("colspan", "1")):
                    raise ValueError()
                put("column_widths", tuple(_number(v.strip(), 4096) for v in raw))
            except (ValueError, TypeError):
                reject("column_widths")
    if tag.has_attr("style"):
        for declaration in str(tag["style"]).split(";"):
            if not declaration.strip():
                continue
            name, separator, raw = declaration.partition(":")
            name, raw = name.strip().lower(), raw.strip().lower()
            target = {"color": "color", "background-color": "background",
                      "text-align": "align", "vertical-align": "valign",
                      "width": "width"}.get(name)
            if not separator or target is None:
                reasons.append("Unsupported presentation declaration: " + name[:80])
                continue
            try:
                if target == "width":
                    width(raw)
                elif target in {"color", "background"}:
                    put(target, _color(raw))
                elif raw in ({"left", "center", "right", "justify"} if target == "align"
                             else {"top", "middle", "bottom"}):
                    put(target, raw)
                else:
                    raise ValueError()
            except ValueError:
                reject(target)
    semantic = str(tag.get("data-type", ""))
    macro = tag.get("data-macro-name") or tag.get("data-extension-key")
    panel = semantic.removeprefix("panel-") if semantic.startswith("panel-") else macro
    if panel in _PANELS:
        put("macro", panel)
        if panel == "custom" and tag.has_attr("data-color"):
            try:
                put("background", _color(str(tag["data-color"])))
            except ValueError:
                reject("background")
    if semantic == "status":
        if tag.has_attr("data-color"):
            raw = str(tag["data-color"])
            if raw in {"neutral", "purple", "blue", "red", "yellow", "green"}:
                put("status_color", raw)
            else:
                reject("status_color")
        if tag.has_attr("data-status-style"):
            if tag["data-status-style"] in {"bold", "subtle"}:
                put("status_style", tag["data-status-style"])
            else:
                reject("status_style")
    if kind == "code":
        for value in tag.get("class", []):
            language = value.removeprefix("language-")
            if value.startswith("language-") and language in _LANGUAGES:
                put("language", language)
            else:
                reasons.append("Unsupported presentation code class")
    if semantic in _COLUMN_PRESETS or semantic == "layout-section":
        try:
            columns = [c for c in tag.children if getattr(c, "name", None)]
            if (not 1 <= len(columns) <= 3
                    or any(c.get("data-type") != "column" for c in columns)
                    or any(str(c).strip() for c in tag.children
                           if not getattr(c, "name", None))):
                raise ValueError()
            preset = _COLUMN_PRESETS.get(semantic)
            if preset and len(columns) != len(preset):
                raise ValueError()
            if any(c.has_attr("data-width") for c in columns):
                widths = tuple(_number(c.get("data-width"), 100) for c in columns)
                if sum(Decimal(w) for w in widths) != 100:
                    raise ValueError()
            elif preset:
                widths = preset
            else:
                raise ValueError()
            put("columns", widths)
            if tag.has_attr("data-column-rule-style"):
                if tag["data-column-rule-style"] != "solid":
                    raise ValueError()
                put("column_rule", "solid")
        except ValueError:
            reject("columns")
            reasons.append("Unsupported presentation layout allocation")
    if kind in {"colgroup", "col"}:
        for key in list(values):
            if kind != "col" or key != "width":
                reject(key)
    if "width" in values:
        unit, value = values.pop("width")
        values["width_percent" if unit == "%" else "width_px"] = value
    return tuple(sorted(("view." + k, v) for k, v in values.items())), tuple(reasons)


def presentation_html(attrs):
    styles = []
    classes = []
    for key, value in attrs:
        if key in {"view.color", "view.background"}:
            styles.append(("color" if key == "view.color" else "background-color") +
                          ":" + _color(value))
        elif key in {"view.width_px", "view.width_percent"}:
            percent = key == "view.width_percent"
            styles.append("width:" + _number(value, 100 if percent else 4096) +
                          ("%" if percent else "px"))
        elif key == "view.align" and value in {"left", "center", "right", "justify"}:
            styles.append("text-align:" + value)
        elif key == "view.valign" and value in {"top", "middle", "bottom"}:
            styles.append("vertical-align:" + value)
        elif key == "view.layout" and value in _LAYOUTS:
            classes.append("rich-table-" + value)
        elif key == "view.image_layout" and value in {"center", "align-start", "align-end"}:
            classes.append("rich-image-" + value)
        elif key == "view.macro" and value in _PANELS:
            classes.append("rich-panel-" + value)
        elif key == "view.macro" and value == "page-properties":
            classes.append("rich-page-properties")
        elif key == "view.language" and value in _LANGUAGES:
            classes.append("rich-language-" + value)
        elif key == "view.columns":
            if not isinstance(value, tuple) or not 1 <= len(value) <= 3:
                raise ValueError("Invalid column presentation")
            classes.append("rich-columns")
            styles.append("grid-template-columns:" +
                          " ".join("minmax(0," + _number(v, 100) + "fr)" for v in value))
        elif key == "view.column_rule" and value == "solid":
            classes.append("rich-column-rule")
        elif key == "view.status_color" and value in {
                "neutral", "purple", "blue", "red", "yellow", "green"}:
            classes.append("rich-status-" + value)
        elif key == "view.status_style" and value in {"bold", "subtle"}:
            classes.append("rich-status-" + value)
    return " ".join(classes), ";".join(styles)


def table_widths(children):
    rows = []
    widths = {}
    source_extent = 0
    for node in children:
        if node.kind == "tr":
            rows.append(node)
        elif node.kind in {"thead", "tbody"}:
            rows.extend(n for n in node.children if n.kind == "tr")
        elif node.kind == "colgroup":
            for column in node.children:
                if column.kind != "col":
                    continue
                attrs = dict(column.attrs)
                end = source_extent + attrs.get("span", 1)
                if end > 4096:
                    raise ValueError("Table column presentation resource limit exceeded")
                for unit, key in (("px", "view.width_px"), ("%", "view.width_percent")):
                    if key in attrs:
                        widths.update((i, (unit, attrs[key])) for i in range(source_extent, end))
                source_extent = end
    active = []
    conflict = False
    extent = source_extent
    for row_index, row in enumerate(rows):
        active = [(a, b, end) for a, b, end in active if end > row_index]
        cursor = 0
        interval = 0
        pending = []
        for cell in row.children:
            if cell.kind not in {"td", "th"}:
                continue
            while interval < len(active):
                start, stop, _ = active[interval]
                if stop <= cursor:
                    interval += 1
                elif start <= cursor:
                    cursor = stop
                    interval += 1
                else:
                    break
            attrs = dict(cell.attrs)
            span = attrs.get("colspan", 1)
            for offset, width in enumerate(attrs.get("view.column_widths", ())):
                column = cursor + offset
                value = ("px", width)
                if column in widths and widths[column] != value:
                    conflict = True
                widths[column] = value
            if attrs.get("rowspan", 1) > 1:
                pending.append((cursor, cursor + span, row_index + attrs["rowspan"]))
            cursor += span
            extent = max(extent, cursor)
        active = sorted([*active, *pending])
    if widths and extent > 4096:
        raise ValueError("Table column presentation resource limit exceeded")
    return widths, conflict, extent


def table_column_hints(children):
    _, conflict, _ = table_widths(children)
    if not conflict:
        return children, ()

    def clear(node):
        if node.kind == "table":
            return node
        return replace(node, attrs=tuple((k, v) for k, v in node.attrs
                                        if k != "view.column_widths"
                                        and not (node.kind == "col" and k in {
                                            "view.width_px", "view.width_percent"})),
                       children=tuple(clear(n) for n in node.children))
    return tuple(clear(n) for n in children), ("Conflicting presentation column hints omitted",)
