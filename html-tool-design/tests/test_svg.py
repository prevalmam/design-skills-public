"""Standalone SVG tests use the installed design values, without network fonts."""
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from validate import read, validate


def figure(content, css=""):
    tokens = read(ROOT/"assets/design-tokens.css")
    light = json.loads(read(ROOT/"assets/rules.json"))["tokens"]["lightFonts"]
    for key, value in light.items():
        tokens = re.sub(key+r": [^;]+;", key+": "+value+";", tokens)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" data-ui-mode="light"
      viewBox="0 0 240 120" fill="var(--color-black)"
      font-size="var(--font-size-medium)" font-family="var(--font-body)">
      <style id="design-tokens"><![CDATA[{tokens}]]></style>
      <style><![CDATA[{css}]]></style>{content}</svg>'''


TEXT = '<text x="12" y="30">Example</text>'


class Svg(unittest.TestCase):
    def audit(self, data, static=False):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"image.SVG"
            p.write_text(data, encoding="utf8")
            return validate(p, static)

    def test_static(self):
        r = self.audit(figure(TEXT), True)
        self.assertEqual((r["status"],r["violations"]), ("INCOMPLETE",[]))
        self.assertEqual(r["measurements"],[])

    def test_paint_and_file_sources(self):
        for content, css, key in [
            ('<path stroke="#123456"/>',"","COLOR"),
            ('<rect style="fill:blue"/>',"","COLOR"),
            ('<g fill-opacity=".5"/>',"","COLOR"),
            ('<linearGradient id="g"/>',"","COLOR"),
            ('<g/>',"@media print{g:hover{fill:color-mix(in srgb,white,black)}}","COLOR"),
            ('<image href="external.png"/>',"","FILE"),
            ('<use xmlns:xlink="http://www.w3.org/1999/xlink" xlink:href="other.svg#h"/>',"","FILE"),
            ('<g/>','@font-face{font-family:Test;src:url(https://invalid.example/f)}',"FILE"),
            ('<text font-size="32">x</text>',"","FONT"),
            ('<text font-family="Arial">x</text>',"","FONT"),
            ('<rect fill="var(--color-fake)"/>',"","TOKEN")]:
            with self.subTest(content=content, css=css):
                r = self.audit(figure(content,css),True)
                self.assertIn(key, {i["id"] for i in r["violations"]}, r)

    def test_invalid_xml_and_tokens(self):
        for data, key in [('<svg>',"VIEW"),
                          (figure(TEXT).replace('#1A202C','#000000'),"TOKEN"),
                          (figure(TEXT).replace('data-ui-mode="light"',''),"FONT")]:
            r = self.audit(data,True)
            self.assertIn(key, {i["id"] for i in r["violations"]}, r)

    def test_transforms_and_stroke(self):
        r = self.audit(figure('<g transform="translate(230,0)">'+TEXT+'</g>'
                              '<path d="M0 5V60" stroke-width="4" stroke="var(--color-gray)"/>'))
        self.assertEqual(r["status"], "FAIL", r)
        self.assertEqual(sum(i["id"]=="SVG-BOUNDS" for i in r["violations"]), 2, r)

    def test_overlaps_are_warnings(self):
        r = self.audit(figure(TEXT+TEXT))
        self.assertEqual(r["status"], "PASS", r)
        self.assertEqual(r["summary"], dict(errors=0,warnings=1))
        self.assertEqual(r["violations"][0]["id"], "SVG-OVERLAP")

    def test_no_left_edge_rule(self):
        r = self.audit(figure(TEXT+'<text x="43" y="75">Second</text>'))
        self.assertEqual(r["status"],"PASS",r)
        self.assertEqual(r["violations"],[])

    def test_runtime_paint_and_font(self):
        r = self.audit(figure(TEXT+"""<script>
        const s=document.querySelector('text').style;
        s.fill='red'; s.fontFamily='serif';
        </script>"""))
        self.assertEqual(r["status"],"FAIL",r)
        self.assertEqual({i["id"] for i in r["violations"]},{"COLOR","FONT"})

    def test_table_entry(self):
        import runpy
        audit = runpy.run_path(str(ROOT.parent/'technical-table-design/scripts/validate_table.py'))['validate']
        table = '''<g role="table" data-table-type="record" aria-label="Data">
        <g role="row"><g role="columnheader" data-column-type="integer">
        <text x="20" y="25">Qty</text></g></g>
        <g role="row"><g role="cell"><text x="25" y="65">3</text></g></g></g>'''
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'r.svg'
            p.write_text(figure(table),encoding='utf8')
            r=audit(p)
            self.assertEqual(r['status'],'PASS',r)
            self.assertTrue(r['tables'][0]['canFinalize'])
            p.write_text(figure(TEXT),encoding='utf8')
            self.assertEqual(audit(p)['status'],'INCOMPLETE')

    def test_matrix_guide_and_dimensions(self):
        groups = ['<g role="table" aria-label="Test" data-table-type="matrix">']
        css = ['.active,.focus,.guide{visibility:hidden;pointer-events:none}',
               'text{pointer-events:none}.hit{pointer-events:all;fill:none}']
        for y in range(3):
            groups.append('<g role="row">')
            for x in range(3):
                role = 'columnheader' if not y else 'rowheader' if not x else 'cell'
                key = f'g{y}{x}'
                groups.append(f'<g id="{key}" role="{role}" transform="translate({80*x} {40*y})"')
                if role=='cell':
                    groups.append(' tabindex="0" data-column-type="category"><rect class="hit" width="80" height="40"/>')
                    groups.append('<rect class="focus" width="80" height="40" fill="var(--color-yellow)"/>')
                    if x==2:
                        groups.append('<path class="guide horizontal" stroke="var(--color-gray)" d="M-80 5H0"/>')
                    if y==2:
                        groups.append('<path class="guide vertical" stroke="var(--color-gray)" d="M5 -40V0"/>')
                    css.append(f'svg:has(#{key}:is(:hover,:focus)) :is(#g{y}0 .active,#g0{x} .active,'
                               f'#{key} .guide,#{key} .focus){{visibility:visible}}')
                else:
                    groups.append('><rect class="active" width="80" height="40" fill="var(--color-yellow)"/>')
                groups.append('<text x="20" y="25">OK</text></g>')
            groups.append('</g>')
        data = figure(''.join(groups)+'</g>',''.join(css))
        r = self.audit(data)
        self.assertEqual(r['status'],'PASS',r)
        self.assertTrue(r['measurements'][0]['tables'][0]['canFinalize'])
        bad = data.replace('class="hit" width="80"', 'class="hit" width="75"',1)
        r = self.audit(bad.replace(':hover,:focus',':hover'))
        self.assertEqual(r['status'],'FAIL',r)
        self.assertTrue({'TABLE-GUIDE','TABLE-MATRIX'} <= {i['id'] for i in r['violations']},r)
