import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from validate import read, validate

BASE = read(ROOT/"assets/example.html")


def style(decl):
    return BASE.replace("</style>\n<script", "\n"+decl+"</style>\n<script")


class Tests(unittest.TestCase):
    def audit(self, text, static=True):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.html"
            p.write_text(text,encoding="utf-8")
            return validate(p,static)

    def require(self,text,rule,static=True):
        result=self.audit(text,static)
        self.assertEqual(result["status"],"INCOMPLETE" if static else "FAIL",result)
        self.assertIn(rule,[v["id"] for v in result["violations"]],result)

    def test_static(self):
        r=self.audit(BASE)
        self.assertEqual(r["status"],"INCOMPLETE")
        self.assertEqual(r["violations"],[])

    def test_tokens(self):
        for old,new,rule in [
            ("--space-8: 8px","--space-8: 9px","TOKEN"),
            ("--ui-line:", "--space-64:64px; --ui-line:", "TOKEN"),
            ("--ui-line:", "--font-size-xl:32px; --ui-line:", "TOKEN"),
            ("--ui-line:", "--space-8:8px; --ui-line:", "TOKEN"),
            ("--color-black: #1A202C","--color-black:#111111","TOKEN"),
            ("description","other","TYPE"),
            ('data-ui-type="action">一覧','>一覧','TYPE'),
            ("<main>",'<main style="margin-left:8px">',"SPACE"),
            ("<main>",'<main><script src="x.js"></script>',"FILE"),
            ('content="light"','content="standard"',"FONT")]:
            with self.subTest(new=new):
                self.require(BASE.replace(old,new),rule)

    def test_css(self):
        for decl,rule in [
            ("padding:13px","SPACE"),("padding:8px","SPACE"),
            ("padding-inline-end:calc(var(--space-8) + 1px)","SPACE"),
            ("gap:var(--ui-line)","SPACE"),("margin:var(--space-8,0)","SPACE"),
            ("color:orange","COLOR"),("background:#FFFFFF","COLOR"),
            ("opacity:.5","COLOR"),("color:color-mix(in srgb,red,blue)","COLOR"),
            ("--space-8: 8px","TOKEN"),("border-radius:4px","DIM"),
            ("width:96px","DIM"),("font-size:14px","FONT"),
            ("font-family:Arial","FONT"),("height:var(--ui-unknown)","TOKEN")]:
            with self.subTest(decl=decl):
                self.require(style("@media (min-width:1px){button{"+decl+"}}"),rule)

    def test_ok(self):
        r=self.audit(BASE,False)
        self.assertEqual(r["status"],"PASS",r)
        self.assertEqual(len(r["measurements"]),2)
        self.assertEqual(r["measurements"][0]["components"][0]["dimensions"],["96x40"])

    def test_inventory(self):
        r=self.audit(BASE.replace('<button data-ui-type="action">一覧</button>', ''),False)
        self.assertEqual(r["status"],"PASS",r)
        self.assertEqual(r["measurements"][0]["singleUse"],["action"])

    def test_size(self):
        self.require(style("button:first-child{width:var(--ui-action-height)}"),"BOX",False)

    def test_scroll(self):
        self.require(style("body{height:200vh;width:200vw}"),"VIEW",False)

    def test_hidden(self):
        self.require(style("body{overflow:hidden} header{transform:translateX(200vw)}"),"VIEW",False)

    def test_local_scroll(self):
        r=self.audit(BASE.replace("514","514 "*5000),False)
        self.assertEqual(r["status"],"PASS",r)

    def test_mono(self):
        self.require(BASE.replace("font-family:var(--font-mono)","font-family:var(--font-body)"),"FONT",False)

    def test_clipped_text(self):
        self.require(style("main{overflow:hidden;height:1px}"),"VIEW",False)

    def test_js_error(self):
        r=self.audit(BASE+"<script>throw Error('test')</script>",False)
        self.assertEqual(r["status"],"INCOMPLETE",r)


if __name__=="__main__":
    unittest.main()
