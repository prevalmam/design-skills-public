"""SVG adapter for validate.py. CSS checks and report policy belong to Audit."""
import math
import re
import runpy
import xml.etree.ElementTree as ET
from pathlib import Path

import tinycss2 as css

HERE = Path(__file__).resolve().parent
SVG = "{http://www.w3.org/2000/svg}"
PRESENTATION = {
    "fill", "stroke", "color", "opacity", "fill-opacity", "stroke-opacity",
    "font", "font-size", "font-family", "filter", "mix-blend-mode",
    "stop-color", "stop-opacity", "flood-color", "flood-opacity", "lighting-color",
    "clip-path", "mask", "cursor", "marker-start", "marker-mid", "marker-end",
}


def viewport(root):
    box = root.get("viewBox")
    if box is not None:
        x, y, w, h = map(float, re.split(r"[\s,]+", box.strip()))
        if not all(map(math.isfinite, (x, y, w, h))) or min(w, h) <= 0:
            raise ValueError("invalid viewBox")
    else:
        w, h = 300, 150
    def length(key, default):
        value = root.get(key, "").strip()
        if not value or value.endswith("%"):
            return math.ceil(default)
        return math.ceil(float(value.removesuffix("px")))
    return [length("width", w), length("height", h)]


def inspect_svg(audit, text):
    if re.search(r"<!DOCTYPE\b|<\?xml-stylesheet\b", text, re.I):
        audit.issue("offline", "SVG DTD / stylesheet processing instruction")
        return
    try:
        root = ET.fromstring(text)
        if root.tag != SVG + "svg":
            raise ValueError("expected a standalone SVG with the SVG namespace")
        audit.view = viewport(root)
        if min(audit.view) <= 0:
            raise ValueError("non-positive SVG dimensions")
    except (ET.ParseError, ValueError, OverflowError) as exc:
        audit.view = None
        audit.issue("viewport", str(exc))
        return

    audit.mode = root.get("data-ui-mode", "standard")
    if audit.mode not in ("standard", "light"):
        audit.issue("definitions", "data-ui-mode")
    audit.faces = set()
    sheets, definitions = [], []
    for style in root.iter(SVG + "style"):
        for rule in css.parse_stylesheet(style.text or "", skip_whitespace=True, skip_comments=True):
            if (style.get("id") == "design-tokens" and rule.type == "qualified-rule"
                    and css.serialize(rule.prelude).strip() == ":root"):
                definitions.append(rule)
            else:
                sheets.append(rule)
    if len(definitions) != 1:
        audit.issue("definitions", "expected one :root in style#design-tokens")
    audit.check_tokens(definitions[0] if definitions else None)
    audit.block(sheets, None, 1)
    for i, el in enumerate(root.iter()):
        name = el.tag.split("}")[-1]
        loc = name + ("#" + el.get("id") if el.get("id") else f"[{i}]")
        if name in ("linearGradient", "radialGradient", "filter") and not audit.cfg["colors"]["allowDerived"]:
            audit.issue("palette", loc)
        if name in ("foreignObject", "animate", "set", "animateTransform", "animateMotion", "animateColor"):
            audit.missing.append(loc + " requires separate rendering inspection")
        for attr, value in el.attrib.items():
            key = attr.split("}")[-1]
            if key in ("src", "href", "base") and not value.strip().lower().startswith(("#", "data:")):
                audit.issue("offline", loc + "@" + key)
            if key == "style":
                audit.block(css.parse_declaration_list(value), None, 1, loc)
            if key in PRESENTATION:
                ts = css.parse_component_value_list(value, skip_comments=True)
                audit.decl(key, [t for t in ts if t.type != "whitespace"], loc+"@"+key, False, False)
    audit.check_fonts()


def measure_svg(audit, page):
    script = (HERE / "measure_svg.js").read_text(encoding="utf-8")
    cfg = audit.cfg
    args = dict(palette=[v for k, v in audit.base.items() if k.startswith(cfg["tokens"]["groups"]["palette"])],
                sizes=[audit.vars.get(k, "") for k in cfg["tokens"]["sizes"]],
                families=[(cfg["tokens"]["lightFonts"] if audit.mode == "light" else audit.base)[k]
                          for k in cfg["tokens"]["lightFonts"]],
                standard=audit.mode == "standard", tolerance=cfg["runtime"]["tolerancePx"],
                mono=cfg["selectors"]["mono"])
    result = page.evaluate(script, args)
    for check, msg in result.pop("errors"):
        audit.issue(check, msg)
    audit.missing.extend(result.pop("incomplete"))
    if result["tableCount"]:
        checker = HERE.parents[1] / "technical-table-design/scripts/validate_table.py"
        if not checker.is_file():
            audit.missing.append("technical-table-design unavailable")
        else:
            reports = runpy.run_path(str(checker))["inspect_svg_page"](page)
            result["tables"] = reports
            for table in reports:
                audit.missing.extend(table["incomplete"])
                for issue in table["issues"]:
                    audit.issues.append(dict(id="TABLE-"+issue["id"], severity=issue["severity"],
                                             message=table["name"]+" "+issue["message"]))
    return result
