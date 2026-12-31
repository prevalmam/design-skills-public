import sys
import tempfile
import unittest
from pathlib import Path
from fixture import example, ROOT, read
from matrix_fixture import matrix

sys.path.insert(0,str(ROOT/'scripts'))
from validate_table import validate


class Tables(unittest.TestCase):
    def audit(self,s):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'tool.html'
            p.write_text(s,encoding='utf8')
            return validate(p)

    def test_reference(self):
        self.assertEqual(read(ROOT/'assets/example.html'),example())
        result=self.audit(example())
        self.assertEqual(result['status'],'PASS',result)
        self.assertLess(max(abs(c['extra']) for c in result['tables'][0]['columns']),1)

    def test_table_type_required(self):
        for kind in (None, '', 'technical', 'unknown', 'RECORD', 'matrix '):
            with self.subTest(kind=kind):
                attr='' if kind is None else f' data-table-type="{kind}"'
                s=example().replace('<table data-table-type="record"', '<table'+attr)
                r=self.audit(s)
                self.assertEqual(r['status'],'FAIL',r)
                table=r['tables'][0]
                self.assertEqual(table['tableType'],kind)
                self.assertFalse(table['canFinalize'])
                self.assertIn('TYPE',[e['id'] for e in table['issues']])

    def test_table_types_share_checks(self):
        for kind in ('record','matrix'):
            with self.subTest(kind=kind):
                s=example() if kind=='record' else matrix()
                r=self.audit(s)
                self.assertEqual(r['status'],'PASS',r)
                self.assertEqual(r['tables'][0]['tableType'],kind)
                self.assertTrue(r['tables'][0]['canFinalize'])
                old,new=('>0021<','>0029<') if kind=='record' else ('>S01<','>S09<')
                r=self.audit(s.replace(old,new,1))
                self.assertEqual(r['status'],'FAIL',r)
                self.assertIn('DATA',[e['id'] for e in r['tables'][0]['issues']])

    def test_hidden_table_also_requires_type(self):
        r=self.audit(example().replace('</main>', '</main><table hidden id="other"></table>'))
        self.assertEqual(r['status'],'FAIL',r)
        tables={t['name']:t for t in r['tables']}
        self.assertTrue(tables['設定一覧']['canFinalize'])
        self.assertFalse(tables['other']['canFinalize'])
        self.assertEqual(tables['other']['issues'][0]['id'],'TYPE')

    def test_integrated_table_type(self):
        import runpy
        common=runpy.run_path(str(ROOT.parent/'html-tool-design/scripts/validate.py'))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.html'
            p.write_text(example().replace('<table data-table-type="record"', '<table'),encoding='utf8')
            r=common['validate'](p)
            self.assertEqual(r['status'],'FAIL',r)
            self.assertIn('TABLE-TYPE',[e['id'] for e in r['violations']])

    def test_invalid(self):
        for a,b,code in [
          ('data-column-type="integer">ID','data-column-type="mixed">ID','COL'),
          ('>1.235<','>1.23<','DATA'),
          ('>0</td>','></td>','DATA'),
          ('>0021<','>1E-2<','COL'),
          ('>基本料<','>未記入<','DATA'),
          ('</style>','td:first-child{text-align:left!important}</style>','ALIGN'),
          ('</style>','td{white-space:normal!important}</style>','WRAP'),
          ('</style>','th{border:0!important}</style>','LINE'),
          ('</style>','[data-decimal-spacer]{display:none!important}</style>','ALIGN'),
          ('data-state="not-applicable">—','data-state="missing">未記入','FINAL')]:
            with self.subTest(a=a,b=b):
                r=self.audit(example().replace(a,b))
                self.assertEqual(r['status'],'FAIL',r)
                self.assertIn(code,[v['id'] for v in r['tables'][0]['issues']],r)

    def test_draft(self):
        s=example().replace('data-state="not-applicable">—','data-state="undecided">未決定').replace('<table data-table','<table data-stage="draft" data-table')
        s=s.replace('["0024", "Notes", "備考", "R", "—"]','["0024", "Notes", "備考", "R", "未決定"]')
        r=self.audit(s)
        self.assertEqual(r['status'],'PASS',r)
        self.assertFalse(r['tables'][0]['canFinalize'])
        self.assertEqual(r['tables'][0]['pending'],1)

    def test_row_membership(self):
        s=example()
        for name,html in [
            ('omitted',s.replace(', ["0024", "Notes", "備考", "R", "—"]','')),
            ('mismatch',s.replace('["0021", "BasicRate"', '["9999", "BasicRate"')),
            ('state',s.replace('["0024", "Notes", "備考", "R", "—"]','["0024", "Notes", "備考", "R", "0"]')),
            ('duplicate',s.replace('</script></html>',"""
                const body=document.querySelector('tbody');
                body.rows[1].replaceWith(body.rows[0].cloneNode(true));
                </script></html>"""))]:
            with self.subTest(name=name):
                r=self.audit(html)
                self.assertEqual(r['status'],'FAIL',r)
                self.assertFalse(r['tables'][0]['canFinalize'])
                self.assertIn('DATA',[e['id'] for e in r['tables'][0]['issues']])

    def test_valid_duplicate(self):
        s=example().replace('["0022", "ExtraRate", "追加料", "R", "0"]',
                            '["0021", "BasicRate", "基本料", "RW", "-12.50"]')
        s=s.replace('</script></html>',"""
            const body=document.querySelector('tbody');
            body.rows[1].replaceWith(body.rows[0].cloneNode(true));
            </script></html>""")
        r=self.audit(s)
        self.assertEqual(r['status'],'PASS',r)
        self.assertTrue(r['tables'][0]['canFinalize'])

    def test_sorted_subset(self):
        s=example().replace('</script></html>',"""
            const body=document.querySelector('tbody');
            body.rows[1].remove();
            body.prepend(body.lastElementChild);
            </script></html>""")
        r=self.audit(s)
        self.assertEqual(r['status'],'PASS',r)
        self.assertTrue(r['tables'][0]['canFinalize'])

    def test_table_semantics(self):
        s=example()
        unnamed=s.replace(' aria-label="設定一覧"','')
        for html in (unnamed, s.replace(' scope="col"','',1)):
            r=self.audit(html)
            self.assertEqual(r['status'],'FAIL',r)
            self.assertIn('COL',[e['id'] for e in r['tables'][0]['issues']])
            self.assertFalse(r['tables'][0]['canFinalize'])
        for html in (unnamed.replace('<thead>', '<caption>設定一覧</caption><thead>'),
                     unnamed.replace('<main>', '<main><span id="label">設定一覧</span>').replace('<table ', '<table aria-labelledby="label" ')):
            self.assertEqual(self.audit(html)['status'],'PASS')

    def test_filter_error_blocks_finalization(self):
        s=example().replace('<main>',"""<input type="search" data-table-filter
            oninput="document.querySelector('table').style.width=this.value?'840px':''"><main>""")
        r=self.audit(s)
        self.assertEqual(r['status'],'FAIL',r)
        self.assertIn('WIDTH',[e['id'] for e in r['tables'][0]['issues']])
        self.assertFalse(r['tables'][0]['canFinalize'])

    def test_guard(self):
        from playwright.sync_api import sync_playwright
        import os
        with sync_playwright() as pw:
            exe=os.environ.get('HTML_CHECK_CHROMIUM')
            if not exe and not Path(pw.chromium.executable_path).exists() and os.getenv('LOCALAPPDATA'):
                paths=sorted((Path(os.environ['LOCALAPPDATA'])/'ms-playwright').glob('chromium_headless_shell-*/*/chrome-headless-shell.exe'))
                if paths:
                    exe=str(paths[-1])
            b=pw.chromium.launch(executable_path=exe)
            page=b.new_page(offline=True)
            page.set_content(example())
            cfg=__import__('json').loads(read(ROOT/'assets/table-rules.json'))
            self.assertEqual(page.evaluate("""cfg=>['0','—','未使用','未記入','未決定','エラー','',null,'1e5','""'].map(v=>TechnicalTable.checkRows(cfg,['integer'],[[v]]).canFinalize)""",cfg),
                             [True]*3+[False]*7)
            b.close()

    def test_no_source(self):
        r=self.audit(example().replace('data-source="0021"',''))
        self.assertEqual(r['status'],'INCOMPLETE')
        self.assertFalse(r['tables'][0]['canFinalize'])

    def test_unmeasured(self):
        r=self.audit(example().replace('TechnicalTable.prepare(document','// TechnicalTable.prepare(document'))
        self.assertEqual(r['status'],'INCOMPLETE')
        self.assertFalse(r['tables'][0]['canFinalize'])

    def test_integrated(self):
        import runpy
        common=runpy.run_path(str(ROOT.parent/'html-tool-design/scripts/validate.py'))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.html'
            p.write_text(example().replace('>0021<','>0030<'),encoding='utf8')
            r=common['validate'](p)
            self.assertEqual(r['status'],'FAIL',r)
            self.assertIn('TABLE-DATA',[e['id'] for e in r['violations']])


if __name__=='__main__':
    unittest.main()
