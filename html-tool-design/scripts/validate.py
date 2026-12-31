"""Validate a local, trusted single-file HTML tool or standalone SVG. Exit 0 pass, 1 fail, 2 incomplete."""
import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if os.getenv("LOCALAPPDATA"):
    sys.path.insert(0, str(Path(os.environ["LOCALAPPDATA"]) / "html-tool-design/deps-v1"))


def read(path):
    return path.read_text(encoding="utf-8-sig")


def clean(tokens):
    return [t for t in tokens if t.type not in ("whitespace", "comment")]


def ref(t):
    if t.type == "function" and t.lower_name == "var":
        args = clean(t.arguments)
        if len(args) == 1 and args[0].type == "ident":
            return args[0].value
    return ""


def walk(tokens):
    for t in tokens:
        yield t
        yield from walk(getattr(t, "arguments", getattr(t, "content", None)) or [])


def root_values(text):
    rules = css.parse_stylesheet(text, skip_comments=True, skip_whitespace=True)
    if len(rules) != 1 or rules[0].type != "qualified-rule" or css.serialize(rules[0].prelude).strip() != ":root":
        raise ValueError("design-tokens must contain a single :root")
    return token_values(rules[0].content)


def token_values(content):
    vals = {}
    for d in css.parse_declaration_list(content, skip_whitespace=True, skip_comments=True):
        if d.type != "declaration" or d.name in vals or d.important:
            raise ValueError("invalid or duplicate token")
        vals[d.name] = css.serialize(d.value).strip()
    return vals


class Audit:
    def __init__(self):
        self.cfg = json.loads(read(ROOT / "assets/rules.json"))
        self.base = root_values(read(ROOT / "assets/design-tokens.css"))
        self.checks = {r["check"]: r for r in self.cfg["checks"]}
        self.issues, self.missing, self.samples = [], [], []
        self.types, self.vars = {}, {}
        self.view = None

    def issue(self, check, message):
        rule = self.checks[check]
        item = dict(id=rule["id"], severity=rule["severity"], message=message)
        if item not in self.issues:
            self.issues.append(item)

    def check_tokens(self, svg_rule=None):
        if svg_rule is not None:
            try:
                self.vars = token_values(svg_rule.content)
            except ValueError as ex:
                self.issue("definitions", str(ex))
        policy = self.cfg["tokens"]
        expected = dict(self.base)
        if self.mode == "light":
            expected.update(policy["lightFonts"])
        for key, val in expected.items():
            if key not in policy["sizes"] and self.vars.get(key) != val:
                self.issue("definitions", key + " expected " + val)
        sizes = [self.vars.get(k, "") for k in policy["sizes"]]
        if not all(re.fullmatch(r"\d+(?:\.\d+)?px", v) for v in sizes) or not 0 < float(sizes[0][:-2]) < float(sizes[1][:-2]) < float(sizes[2][:-2]):
            self.issue("typography", "small < medium < large (px)")
        for key in self.vars.keys() - expected.keys():
            if not key.startswith(tuple(policy["allowLocalPrefixes"])) or not re.fullmatch(r"\d+(?:\.\d+)?(?:px|rem|%|vh|vw|dvh)", self.vars[key]):
                self.issue("definitions", key)

    def inspect(self, text):
        soup = BeautifulSoup(text, "html5lib")
        def meta(key):
            tags = soup.find_all("meta", attrs={"name": "ui-" + key})
            return tags[0].get("content", "") if len(tags) == 1 else ""

        self.cfg["palette"] = [k for k in self.base if k.startswith(self.cfg["tokens"]["groups"]["palette"])]
        self.mode = meta("mode")
        if self.mode not in ("standard", "light") or meta("rules-version") != self.cfg["rulesVersion"]:
            self.issue("definitions", "ui-mode / ui-rules-version")
        dims = [meta("min-width"), meta("min-height")]
        if all(re.fullmatch(r"[1-9][0-9]{0,4}", x) for x in dims):
            self.view = list(map(int, dims))
        else:
            self.issue("viewport", "ui-min-width / ui-min-height")
        for el in soup.select('[src],[srcset],[poster],object[data],link[href],base[href],use,image,iframe'):
            for attr in ("src", "poster", "srcset", "data", "href", "xlink:href"):
                val = el.get(attr)
                if val is not None and not val.strip().lower().startswith(("data:", "#")):
                    self.issue("offline", el.name + "@" + attr)
        for sel in ("style#design-tokens", "style#tool-style", 'script#ui-components[type="application/json"]'):
            if len(soup.select(sel)) != 1:
                self.issue("definitions", sel)
        try:
            self.vars = root_values(soup.select_one("style#design-tokens").string or "")
        except (AttributeError, ValueError) as ex:
            self.issue("definitions", str(ex))
        self.check_tokens()
        try:
            def unique(pairs):
                if len(dict(pairs)) != len(pairs):
                    raise ValueError("duplicate component")
                return dict(pairs)
            obj = json.loads(soup.select_one("#ui-components").string or "", object_pairs_hook=unique)
            if not isinstance(obj, dict):
                raise ValueError("expected object")
            for k, v in obj.items():
                if not re.fullmatch("[a-z][a-z0-9-]*", k) or not isinstance(v, dict) or not isinstance(v.get("description"), str) or not v["description"].strip():
                    self.issue("components", k + " requires description")
                else:
                    self.types[k] = v["description"]
        except (ValueError, AttributeError) as ex:
            self.issue("components", str(ex))
        self.controls = {id(el) for el in soup.select(self.cfg["selectors"]["controls"])}
        for el in soup.select(self.cfg["selectors"]["controls"]):
            if el.get("data-ui-type") not in self.types:
                self.issue("components", f"line {el.sourceline} {el.name} data-ui-type")
        self.faces = set()
        for el in soup.find_all("style"):
            if el.get("id") != "design-tokens":
                self.block(css.parse_stylesheet(el.string or ""), soup, el.sourceline or 1)
        for el in soup.select("[style]"):
            self.block(css.parse_declaration_list(el["style"]), soup, el.sourceline or 1, el.name, id(el) in self.controls)
        for el in soup.select("[fill],[stroke],[color],[bgcolor],[font-size]"):
            for p in ("fill", "stroke", "color", "bgcolor", "font-size"):
                if p in el.attrs:
                    self.decl(p, clean(css.parse_component_value_list(el[p])), f"{el.name}@{p}", False, False)
        self.check_fonts()

    def check_fonts(self):
        required = [self.base[k].split(",")[0].strip().strip("\"'") for k in self.cfg["tokens"]["lightFonts"]]
        if self.mode == "standard" and not set(required) <= self.faces:
            self.issue("typography", "embedded " + " / ".join(required))
        if self.mode == "light" and self.faces:
            self.issue("typography", "light mode embeds fonts")

    def block(self, nodes, soup, start, selector="", control=False, face=False):
        family, embedded = "", False
        for node in nodes:
            loc = f"line {start + node.source_line - 1} {selector}"
            if node.type == "error":
                self.issue("definitions", loc + " CSS syntax")
            elif node.type == "at-rule":
                at = node.lower_at_keyword
                if at == "import":
                    self.issue("offline", loc + " @import")
                if at == "property":
                    self.issue("definitions", loc + " @property")
                if node.content is not None:
                    self.block(css.parse_blocks_contents(node.content), soup, start, selector, control, at == "font-face")
            elif node.type == "qualified-rule":
                sel = css.serialize(node.prelude).strip()
                is_control = bool(re.search(r'\b(button|input|textarea|select|data-ui-type)\b', sel))
                if soup is not None:
                    try:
                        is_control |= any(id(el) in self.controls for el in soup.select(sel))
                    except Exception:
                        pass
                self.block(css.parse_blocks_contents(node.content), soup, start, sel, is_control)
            elif node.type == "declaration":
                p, ts = node.lower_name, clean(node.value)
                if face and p == "font-family":
                    family = css.serialize(node.value).strip().strip('"\'')
                if face and p == "src":
                    embedded = "data:" in css.serialize(node.value).lower()
                self.decl(p, ts, loc + " " + p, control, face)
        if face and embedded:
            self.faces.add(family)

    def decl(self, p, ts, loc, control, face):
        cfg = self.cfg
        if p.startswith("--"):
            self.issue("definitions", loc + " redefinition")
        if not ts:
            self.issue("definitions", loc + " empty")
            return
        for t in walk(ts):
            fn = getattr(t, "lower_name", "")
            if t.type == "error":
                self.issue("definitions", loc + " syntax")
            if fn == "var" and ref(t) not in self.vars:
                self.issue("definitions", loc + " " + css.serialize([t]))
            if t.type == "url" or fn == "url":
                url = t.value if t.type == "url" else css.serialize(t.arguments).strip().strip('"\'')
                if not url.lower().startswith(("data:", "#")):
                    self.issue("offline", loc + " url")
            if t.type == "hash" or fn in ("rgb","rgba","hsl","hsla","hwb","lab","lch","oklab","oklch","color","light-dark","device-cmyk"):
                self.issue("palette", loc + " literal")
            if cfg["colors"]["allowDerived"] is False and ("gradient" in fn or fn in ("color-mix","opacity","brightness","contrast","grayscale","invert","saturate","sepia","hue-rotate")):
                self.issue("palette", loc + " " + fn)
        def zero(t):
            return t.type in ("number", "dimension", "percentage") and t.value == 0
        def word(t):
            return t.lower_value if t.type == "ident" else ""
        def group(t, prefix):
            return ref(t).startswith(prefix) and ref(t) in self.base
        spacing = cfg["spacing"]
        if any(p == k or p.startswith(k+"-") for k in spacing["properties"]):
            for t in ts:
                if not (group(t, cfg["tokens"]["groups"]["spacing"]) or spacing["zero"] and zero(t) or spacing["autoMargin"] and p.startswith("margin") and word(t) == "auto"):
                    self.issue("spacing", loc + " " + css.serialize([t]))
        if p == "font" or p == "font-size" and (len(ts)!=1 or ref(ts[0]) not in cfg["tokens"]["sizes"]):
            self.issue("typography", loc)
        if p == "font-family" and not face and (len(ts)!=1 or ref(ts[0]) not in cfg["tokens"]["lightFonts"]):
            self.issue("typography", loc)
        if p.endswith("opacity") and not (len(ts)==1 and css.serialize(ts) in ("1","100%")):
            self.issue("palette", loc)
        if p in ("mix-blend-mode","background-blend-mode","filter","backdrop-filter") and word(ts[0]) not in ("none","normal"):
            self.issue("palette", loc)
        color = p.endswith("color") or p in ("fill","stroke","bgcolor","background")
        edge = p.startswith(("border","outline")) and not p.endswith(("style","collapse","spacing","offset","image"))
        shadow = p in ("box-shadow","text-shadow")
        for t in ts:
            local = ref(t).startswith(tuple(cfg["tokens"]["allowLocalPrefixes"]))
            if color or edge or shadow:
                if p=="background" and (t.type=="url" or getattr(t,"lower_name","")=="url"):
                    continue
                ok = group(t,cfg["tokens"]["groups"]["palette"]) or word(t) in cfg["colors"]["keywords"]
                if edge or shadow:
                    ok |= local or zero(t) or word(t) in ("solid","dashed","dotted","double","inset","outset","hidden")
                if not ok:
                    self.issue("dimensions" if edge and t.type=="dimension" else "palette", loc + " " + css.serialize([t])[:70])
            if control and p in cfg["dimensions"]["properties"] and not (local or zero(t) or css.serialize([t]) in cfg["dimensions"]["free"]):
                self.issue("dimensions", loc)

    def render(self, text, svg_check=None):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            opts = {}
            if os.getenv("HTML_CHECK_CHROMIUM"):
                opts["executable_path"] = os.environ["HTML_CHECK_CHROMIUM"]
            elif os.getenv("LOCALAPPDATA") and not Path(pw.chromium.executable_path).exists():
                available = sorted((Path(os.environ["LOCALAPPDATA"])/"ms-playwright").glob("chromium_headless_shell-*/*/chrome-headless-shell.exe"))
                if available:
                    opts["executable_path"] = str(available[-1])
            browser = pw.chromium.launch(**opts)
            try:
                ctx = browser.new_context(offline=True, service_workers="block")
                ctx.set_default_timeout(8000)
                mime = "image/svg+xml" if svg_check else "text/html"
                def route(r):
                    if r.request.url == "https://check.invalid/" and r.request.is_navigation_request():
                        r.fulfill(content_type=mime+"; charset=utf-8", body=text,headers={"Content-Security-Policy":"default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' blob: data:; style-src 'unsafe-inline'; font-src data:; img-src data: blob:; media-src data: blob:; worker-src blob:; connect-src data: blob:; form-action 'none'"})
                    else:
                        self.issue("offline", "external " + r.request.resource_type)
                        r.abort()
                ctx.route("**/*", route)
                ctx.add_init_script("""window.addEventListener('securitypolicyviolation',e=>{
                    (window.__uiBlocked ||= []).push(e.violatedDirective)
                })""")
                page = ctx.new_page()
                page.on("pageerror", lambda e: self.missing.append(str(e)[:200]))
                other = list(map(max, self.view, self.cfg["runtime"]["additionalViewport"]))
                if any(w*h>32000000 or max(w,h)>16384 for w,h in (self.view,other)):
                    raise ValueError("viewport exceeds browser inspection budget")
                views = [tuple(self.view)] if svg_check else [tuple(self.view), tuple(other)]
                for w,h in dict.fromkeys(views):
                    page.set_viewport_size(dict(width=w,height=h))
                    page.goto("https://check.invalid/")
                    page.wait_for_function("document.fonts.status==='loaded'")
                    page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(1))))")
                    if svg_check:
                        self.samples.append(svg_check(self, page))
                        for directive in page.evaluate("window.__uiBlocked || []"):
                            self.issue("offline", directive)
                        continue
                    sample = page.evaluate(read(ROOT/"scripts/measure.js"), dict(cfg=self.cfg, types=self.types, mode=self.mode))
                    for directive in page.evaluate("window.__uiBlocked || []"):
                        self.issue("offline", directive)
                    for check, msg in sample.pop("errors"):
                        self.issue(check, f"{w}x{h} {msg}")
                    if page.locator("table,[role=grid]").count():
                        import runpy
                        checker=ROOT.parent/"technical-table-design/scripts/validate_table.py"
                        if checker.is_file():
                            reports=runpy.run_path(str(checker))["inspect_page"](page)
                            sample["tables"]=reports
                            for table in reports:
                                label=f"{w}x{h} {table['name']} "
                                self.missing.extend(label+x for x in table["incomplete"])
                                for item in table["issues"]:
                                    self.issues.append(dict(id="TABLE-"+item["id"], severity=item["severity"],
                                                            message=label+item["message"]))
                        else:
                            self.missing.append("technical-table-design unavailable")
                    self.samples.append(sample)
            finally:
                browser.close()

    def result(self):
        self.issues.sort(key=lambda i:(i["id"],i["message"]))
        n = sum(i["severity"]=="error" for i in self.issues)
        return dict(status="INCOMPLETE" if self.missing else "FAIL" if n else "PASS",
                    rulesVersion=self.cfg["rulesVersion"], summary=dict(errors=n,warnings=sum(i["severity"]=="warning" for i in self.issues)),
                    violations=self.issues, incomplete=self.missing, componentTypes=self.types,
                    measurements=self.samples, manual=[r["id"] for r in self.checks.values() if r["severity"]=="manual"])


def validate(path, static=False):
    global css, BeautifulSoup
    audit = None
    try:
        import tinycss2 as css
        from bs4 import BeautifulSoup
        audit = Audit()
        text = read(path)
        if path.suffix.lower() == ".svg":
            import runpy
            svg = runpy.run_path(str(ROOT / "scripts/validate_svg.py"))
            svg["inspect_svg"](audit, text)
            if static:
                audit.missing.append("browser skipped")
            elif audit.view:
                audit.render(text, svg["measure_svg"])
            return audit.result()
        audit.inspect(text)
        if static or not audit.view:
            audit.missing.append("browser skipped")
        else:
            audit.render(text)
    except Exception as ex:
        if not audit:
            return dict(status="INCOMPLETE", incomplete=[str(ex)])
        audit.missing.append(str(ex)[:600])
    return audit.result()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html",type=Path,metavar="HTML_OR_SVG")
    parser.add_argument("--static",action="store_true",help="do not run embedded scripts")
    parser.add_argument("-o","--output",type=Path)
    args=parser.parse_args()
    if args.output and (args.output.suffix.lower()!=".json" or args.output.resolve()==args.html.resolve() or args.output.resolve().is_relative_to(ROOT)):
        parser.error("choose a JSON output outside the skill")
    report=validate(args.html,args.static)
    data=json.dumps(report,ensure_ascii=False,indent=2)+"\n"
    if args.output:
        args.output.write_text(data,encoding="utf-8",newline="\n")
    sys.stdout.buffer.write(data.encode("utf-8"))
    sys.exit({"PASS":0,"FAIL":1,"INCOMPLETE":2}[report["status"]])
