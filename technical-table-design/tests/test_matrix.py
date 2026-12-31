import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright
from fixture import ROOT, read
from matrix_fixture import matrix

sys.path.insert(0,str(ROOT/'scripts'))
from validate_table import inspect_page


class Matrices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw=sync_playwright().start()
        exe=os.environ.get('HTML_CHECK_CHROMIUM')
        if not exe and not Path(cls.pw.chromium.executable_path).exists() and os.getenv('LOCALAPPDATA'):
            paths=sorted((Path(os.environ['LOCALAPPDATA'])/'ms-playwright').glob('chromium_headless_shell-*/*/chrome-headless-shell.exe'))
            if paths:
                exe=str(paths[-1])
        cls.browser=cls.pw.chromium.launch(executable_path=exe)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def load(self,html):
        page=self.browser.new_page(offline=True)
        self.addCleanup(page.close)
        page.set_default_timeout(3000)
        page.set_content(html)
        return page

    def errors(self,p):
        result=inspect_page(p)[0]
        self.assertFalse(result['incomplete'],result)
        return [e['id'] for e in result['issues'] if e['severity']=='error']

    def test_all_or_none_after_resize(self):
        for grid in (False,True):
            p=self.load(matrix(grid))
            for width,angle in [(480,60),(1050,0),(480,60)]:
                p.eval_on_selector('section',f"e=>e.style.maxWidth='{width}px'")
                p.wait_for_function("a=>root.dataset.angle===a",arg=str(angle))
                self.assertEqual(self.errors(p),[])
                for selector,expected in [('name',-angle),('id',0)]:
                    values=p.locator('[data-axis-'+selector+']').evaluate_all(
                        "els=>els.map(e=>{let m=new DOMMatrix(getComputedStyle(e).transform);return Math.round(Math.atan2(m.b,m.a)*180/Math.PI)})")
                    self.assertEqual(values,[expected]*3)
            p=self.load(matrix(grid,short=True))
            self.assertEqual(p.evaluate("root.dataset.angle"),'0')
            self.assertEqual(self.errors(p),[])

    def test_visual_violations(self):
        for style,code in [
            ('[data-axis-name]{transform:none!important} th:last-child [data-axis-name]{transform:rotate(-60deg)!important}','MATRIX'),
            ('[data-axis-id]{transform:rotate(-60deg)}','MATRIX'),
            ('tbody tr:first-child td{height:80px}','MATRIX'),
            ('[data-axis-guide]{height:0!important}','GUIDE'),
            ('[data-axis-guide]{display:none}','GUIDE'),
            ('[data-axis-name]{rotate:10deg}','MATRIX'),
            ('tr:has([data-axis-active]) td{background:yellow}','GUIDE')]:
            with self.subTest(style=style):
                p=self.load(matrix())
                p.add_style_tag(content=style)
                self.assertIn(code,self.errors(p))

    def test_pointer_and_keyboard(self):
        for grid in (False,True):
            p=self.load(matrix(grid))
            cells=p.locator('[data-matrix-cell]')
            cells.last.hover()
            self.assertEqual(p.locator('[data-axis-guide]').count(),2)
            self.assertEqual(p.locator('[data-axis-active]').count(),3)
            p.mouse.move(0,0)
            self.assertEqual(p.locator('[data-axis-active]').count(),0)
            cells.first.focus()
            self.assertEqual(p.locator('[data-axis-guide]').count(),0)
            p.keyboard.press('ArrowRight')
            p.keyboard.press('ArrowDown')
            self.assertTrue(cells.nth(4).evaluate('e=>e===document.activeElement'))
            self.assertEqual(p.locator('[data-axis-guide]').count(),2)
            p.keyboard.press('Tab')
            self.assertEqual(p.locator('[data-axis-active]').count(),0)

    def test_draft(self):
        s=matrix().replace('data-source="–">–','data-state="missing">?',1).replace('"S02", "–", "S03"','"S02", "?", "S03"',1)
        p=self.load(s)
        self.assertIn('FINAL',self.errors(p))
        p.evaluate("root.dataset.stage='draft'")
        self.assertEqual(self.errors(p),[])
        self.assertFalse(inspect_page(p)[0]['canFinalize'])
        self.assertFalse(p.evaluate("TechnicalTable.checkRows(rules,['identifier'],[['?']],'matrix').canFinalize"))
        p.add_style_tag(content='[data-tone="orange"]{color:red!important}')
        self.assertIn('DATA',self.errors(p))

    def test_transition_is_opt_in(self):
        p=self.load(matrix())
        p.evaluate("transition.initialState='S99';root.dataset.initialState='S99'")
        self.assertIn('TRANSITION',self.errors(p))
        p.evaluate("delete root.dataset.tablePurpose")
        self.assertEqual(self.errors(p),[])

    def test_transition_data(self):
        p=self.load(matrix())
        self.assertEqual(p.evaluate("""()=>{
            const test=(s,r)=>TransitionTable.check(s,'matrix',r,s.triggers).canFinalize;
            const data=rows.flatMap(([from,...dest])=>dest.map((to,i)=>[from,transition.triggers[i],to]));
            const record=r=>TransitionTable.check(transition,'record',r).canFinalize;
            return [test(transition,[...rows].reverse()),test({...transition,initialState:null},rows),
              test(transition,rows.slice(1)),record(data),record([...data,data[0]]),
              record([...data.slice(1),['S01','T01','S99']]),record([...data.slice(1),['S01','T01','未記入']])];
        }"""),[True,False,False,True,False,False,False])


class IntegratedMatrices(unittest.TestCase):
    def test_renderers_and_integrated_check(self):
        self.assertEqual(matrix(),read(ROOT/'assets/matrix-example.html'))
        common=runpy.run_path(str(ROOT.parent/'html-tool-design/scripts/validate.py'))
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'sample.html'
            for grid in (False,True):
                f.write_text(matrix(grid),encoding='utf8')
                r=common['validate'](f)
                self.assertEqual(r['status'],'PASS',r['violations'][:3])
            f.write_text(matrix(True).replace(' data-table-type="matrix"','',1),encoding='utf8')
            r=common['validate'](f)
            self.assertIn('TABLE-TYPE',[e['id'] for e in r['violations']])
