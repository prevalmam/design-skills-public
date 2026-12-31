"""Offline smoke/regression tests. Use review-requirements.txt and a browser."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

H=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(H/'scripts'))

class ReleaseTests(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root=Path(work.name)
        self.gate=H/'scripts/release.py'
        self.src=self.root/'input.html'
        self.src.write_bytes((H/'assets/example.html').read_bytes())
        self.audit=self.root/'check'
        self.dest=self.root/'deliver'
    def call(self,*args):
        return subprocess.run([sys.executable,'-B',str(self.gate),*args],capture_output=True)
    def inspect(self,expected,*args):
        r=self.call('inspect',self.src,self.audit,*args)
        self.assertEqual(r.returncode,expected,(r.stdout,r.stderr))
        raw=(self.audit/'audit.json').read_bytes()
        self.key=hashlib.sha256(raw).hexdigest()
        return json.loads(raw)
    def rejected(self,key=None):
        r=self.call('release',self.audit,self.dest,'--reviewed',key or self.key,'--notes','automated refusal probe')
        self.assertNotEqual(r.returncode,0)
        self.assertFalse(self.dest.exists())
    def test_untrusted(self):
        self.inspect(2)
        self.rejected()
    def test_no_list(self):
        self.inspect(2,'--trusted','--require-list','--expected-rows','3')
        self.rejected()
    def test_bad_pitch(self):
        items=''.join('<div data-review-group="rows">'+s+'</div>' for s in ('A','B<br>B','C'))
        self.src.write_text(self.src.read_text(encoding='utf8').replace('</main>',items+'</main>'),encoding='utf8')
        result=self.inspect(1,'--trusted','--require-list','--expected-rows','3')
        self.assertTrue(any('mismatch' in e for e in result['errors']))
        self.rejected()
    def test_evidence(self):
        self.inspect(0,'--trusted')
        self.rejected('wrong-digest')
        original=self.src.read_bytes()
        self.src.write_bytes(original+b' ')
        self.rejected()
        self.src.write_bytes(original)
        (self.audit/'preview.png').write_bytes(b'wrong')
        self.rejected()

    def test_svg_exports(self):
        from test_svg import figure, TEXT
        self.src=self.root/'test.svg'
        self.src.write_text(figure(TEXT),encoding='utf8')
        r=self.inspect(0,'--trusted','--formats','svg,png,jpeg,pdf')
        self.assertEqual(set(r['outputs']),{'svg','png','jpeg','pdf'})

    def svg_input(self,content):
        from test_svg import figure
        self.src=self.root/'rows.svg'
        self.src.write_text(figure(content),encoding='utf8')

    def test_double_count_no_longer_covers_missing_rows(self):
        self.svg_input(''.join(
            f'<rect data-review-group="items" x="8" y="{y-11}" width="12" height="12" '
            f'fill="none" stroke="var(--color-gray)"/>'
            f'<text x="26" y="{y}">Item</text><text x="140" y="{y}">Other</text>'
            for y in [22,52,82]))
        r=self.inspect(2,'--trusted','--expected-rows','6')
        self.assertEqual(r['measuredRows'],3)
        self.assertEqual(len(r['warnings']),3)
        self.assertEqual(r['layout']['groups'][0]['name'],'role:items')
        self.rejected()

    def test_distinct_rows_despite_multiple_markers(self):
        self.svg_input(''.join(
            f'<g data-review-group="items"><rect x="8" y="{y-11}" width="12" height="12" '
            f'fill="none" stroke="var(--color-gray)"/>'
            f'<text data-review-group="items" x="26" y="{y}">Item</text></g>'
            for y in [22,52,82]))
        r=self.inspect(0,'--trusted','--expected-rows','3')
        self.assertEqual(len(set(r['layout']['rowIds'])),3)
        self.assertEqual(len(r['warnings']),3)

    def checkbox_row(self,y):
        return (f'<rect x="50" y="{y-12}" width="16" height="16" fill="none" '
                f'stroke="var(--color-gray)"/><text x="72" y="{y}">Check</text>')

    def test_svg_ambiguous_sibling_markers_cannot_fill_missing_rows(self):
        self.svg_input(''.join(
            f'<g><text data-review-group="items" x="4" y="{y}">Item</text>'
            f'<g>{self.checkbox_row(y)}</g></g><text x="160" y="{z}">Other</text>'
            for y,z in zip([22,52,82],[22,52,94])))
        r=self.inspect(2,'--trusted','--require-list','--expected-rows','6')
        self.assertEqual(r['measuredRows'],3)
        self.assertEqual(sum('ambiguous SVG row marker' in e for e in r['layout']['incomplete']),3)
        self.rejected()

    def test_svg_independent_rows_can_share_a_vertical_position(self):
        self.svg_input(''.join(
            f'<g>{self.checkbox_row(y)}</g>'
            f'<g><text data-review-group="right" x="160" y="{y}">Other</text></g>'
            for y in [22,52,82]))
        r=self.inspect(0,'--trusted','--require-list','--expected-rows','6')
        self.assertEqual(r['measuredRows'],6)
        self.assertFalse(r['layout']['incomplete'])

    def test_svg_outer_wrapper_does_not_group_independent_columns(self):
        left='<g>'+''.join(f'<g>{self.checkbox_row(y)}</g>' for y in (22,52,82))+'</g>'
        right='<g>'+''.join(f'<text data-review-group="right" x="160" y="{y}">Other</text>'
                           for y in (22,52,82))+'</g>'
        self.svg_input(f'<g>{left}{right}</g>')
        r=self.inspect(0,'--trusted','--require-list','--expected-rows','6')
        self.assertEqual(r['measuredRows'],6)
        self.assertEqual({g['name']:g['rows'] for g in r['layout']['groups']},
                         {'checkbox:16':3,'role:right':3})

    def test_svg_outer_wrapper_preserves_ids_with_one_checkbox_row(self):
        left='<g data-review-id="a">'+self.checkbox_row(22)+'</g>'
        right='<g>'+''.join(f'<text data-review-group="right" data-review-id="{k}"'
                            f' x="160" y="{y}">Other</text>' for k,y in zip('bcd',(22,52,82)))+'</g>'
        keys=self.root/'keys.json'
        keys.write_text('["a","b","c","d"]',encoding='utf8')
        for wrapper in ('{}','<g>{}</g>'):
            with self.subTest(wrapper=wrapper):
                self.audit=self.root/('wrapped' if wrapper.startswith('<') else 'separate')
                self.svg_input(wrapper.format(left+right))
                r=self.inspect(0,'--trusted','--require-list','--expected-rows','4','--expected-ids',keys)
                self.assertEqual(r['layout']['rowIds'],list('abcd'))
                self.assertEqual(r['manualGroups'],['checkbox:16'])

    def test_svg_id_on_multirow_text_only_wrapper_is_incomplete(self):
        self.svg_input('<g data-review-id="not-one-row">'+''.join(
            f'<text data-review-group="rows" data-review-id="{k}" x="26" y="{y}">Item</text>'
            for k,y in zip('abc',(22,52,82)))+'</g>')
        keys=self.root/'keys.json'
        keys.write_text('["a","b","c"]',encoding='utf8')
        r=self.inspect(2,'--trusted','--expected-rows','3','--expected-ids',keys)
        self.assertIn('mark a single row ID',r['incomplete'])
        self.rejected()

    def test_svg_id_on_parent_of_one_explicit_text_row_is_checked(self):
        self.svg_input(''.join(
            f'<g data-review-id="{k}"><text data-review-group="rows" x="26" y="{y}">Item</text></g>'
            for k,y in zip('abc',(22,52,82))))
        keys=self.root/'keys.json'
        keys.write_text('["a","b","c"]',encoding='utf8')
        r=self.inspect(0,'--trusted','--expected-rows','3','--expected-ids',keys)
        self.assertEqual(r['layout']['rowIds'],list('abc'))

    def svg_row_id_fixture(self,conflict=False):
        rows=[]
        for y,k,v in zip((22,52,82),'abc','xyz'):
            content=self.checkbox_row(y)
            if conflict:
                content=content.replace('<rect ',f'<rect data-review-id="{v}" ')
            rows.append(f'<g data-review-id="{k}">{content}</g>')
        self.svg_input(''.join(rows))
        keys=self.root/'keys.json'
        keys.write_text(json.dumps(list('xyz' if conflict else 'abc')),encoding='utf8')
        return ['--trusted','--require-list','--expected-rows','3','--expected-ids',keys]

    def test_svg_id_on_parent_without_role_is_checked(self):
        r=self.inspect(0,*self.svg_row_id_fixture())
        self.assertEqual(r['layout']['rowIds'],list('abc'))

    def test_svg_parent_id_conflict_cannot_release(self):
        r=self.inspect(2,*self.svg_row_id_fixture(conflict=True))
        self.assertIn('conflicting row attributes',r['incomplete'])
        self.rejected()

    def test_svg_id_on_multirow_wrapper_is_incomplete(self):
        self.svg_input('<g data-review-id="not-one-row">'+
                       ''.join(self.checkbox_row(y) for y in (22,52,82))+'</g>')
        r=self.inspect(2,'--trusted','--require-list','--expected-rows','3')
        self.assertIn('mark a single row ID',r['incomplete'])
        self.rejected()

    def table_group_boundary_fixture(self,overlap):
        import re
        example=(H.parent/'technical-table-design/assets/example.html').read_text(encoding='utf8')
        start=example.index('[["0021", "BasicRate"')
        end=example.index(']);',start)+1
        source=json.loads(example[start:end])
        template=re.search(r'<tbody>(<tr>.*?</tr>)',example).group(1)
        extra=[]
        for addr,name in [('0025','BasicRateA'),('0026','BasicRateB')]:
            source.append([addr,name,*source[0][2:]])
            extra.append(template.replace('0021',addr).replace('BasicRate',name))
        example=(example[:start]+json.dumps(source,ensure_ascii=False)+example[end:]).replace(
            '</tbody>',''.join(extra)+'</tbody>')
        script="""<script>
const rows=[...document.querySelectorAll('tbody tr')];
rows.forEach((r,i)=>{r.dataset.reviewGroup=i<3?'a':'b';r.dataset.reviewId='r'+i;});
"""
        if overlap:
            script+="""const d=rows[3].getBoundingClientRect().top-rows[2].getBoundingClientRect().top;
rows.slice(3).forEach(r=>r.style.transform='translateY(-'+d+'px)');
"""
        self.src.write_text(example+script+'</script>',encoding='utf8')
        keys=self.root/'keys.json'
        keys.write_text(json.dumps([f'r{i}' for i in range(6)]),encoding='utf8')
        return ['--trusted','--require-list','--expected-rows','6','--expected-ids',keys]

    def test_table_zero_whitespace_at_group_boundary_is_valid(self):
        r=self.inspect(0,*self.table_group_boundary_fixture(overlap=False))
        a,b=r['layout']['groups']
        last=a['items'][-1]
        self.assertEqual(b['items'][0]['top']-last['top'],last['height'])
        self.assertEqual(a['pitches'],[0,0])
        self.assertEqual(b['pitches'],[0,0])
        self.assertFalse(r['manualGroups'])

    def test_table_row_start_at_group_boundary_cannot_overlap(self):
        r=self.inspect(1,*self.table_group_boundary_fixture(overlap=True))
        a,b=r['layout']['groups']
        self.assertEqual(a['items'][-1]['top'],b['items'][0]['top'])
        self.assertTrue(any('overlapping row starts' in e for e in r['errors']))
        self.rejected()

    def test_table_group_break_is_not_measured_as_whitespace(self):
        example=(H.parent/'technical-table-design/assets/example.html').read_text(encoding='utf8')
        self.src.write_text(example +
            '<script>document.querySelectorAll("tbody tr")[2].dataset.reviewGroup="special"</script>',
            encoding='utf8')
        r=self.inspect(0,'--trusted','--require-list','--expected-rows','4')
        groups=r['layout']['groups']
        auto=next(g for g in groups if g['name'].startswith('table:'))
        self.assertEqual([len(s['ids']) for s in auto['sections']],[2,1])
        self.assertEqual(auto['pitches'],[0])
        self.assertEqual(len(r['manualGroups']),3)
        self.rejected()

    def test_html_coincident_rows_fail_even_with_unique_expected_ids(self):
        example=self.src.read_text(encoding='utf8')
        items=''.join(f'<div data-review-group="items" data-review-id="{k}">{k}</div>' for k in 'abc')
        self.src.write_text(example.replace('main {','main {position:relative;')
                            .replace('header {','main div {position:absolute;top:var(--space-32);'
                                     'left:var(--space-16)} header {')
                            .replace('</main>',items+'</main>'),encoding='utf8')
        keys=self.root/'ids.json'
        keys.write_text('["a","b","c"]',encoding='utf8')
        r=self.inspect(1,'--trusted','--require-list','--expected-rows','3','--expected-ids',keys)
        self.assertEqual(r['layout']['groups'][0]['pitches'],[0,0])
        self.assertTrue(any('overlapping row starts' in e for e in r['errors']))
        self.rejected()

    def test_original_ids_same_count_different_members(self):
        self.svg_input(''.join(f'<text data-review-group="r" data-review-id="{i}" x="22" y="{y}">Row</text>'
                               for i,y in zip('abc',[22,52,82])))
        keys=self.root/'ids.json'
        keys.write_text('["a","b","x"]')
        r=self.inspect(2,'--trusted','--expected-rows','3','--expected-ids',keys)
        self.assertIn('IDs differ',r['incomplete'])
        self.rejected()

    def test_two_independent_pairs_need_individual_review(self):
        self.svg_input(''.join(f'<text x="{x}" y="{y}" data-review-group="{k}">Row</text>'
                               for k,x in [('a',20),('b',120)] for y in (25,60)))
        r=self.inspect(0,'--trusted','--expected-rows','4')
        self.assertEqual(r['manualGroups'],['role:a','role:b'])
        self.rejected()
        args=['release',self.audit,self.dest,'--reviewed',self.key,'--notes','synthetic test only',
              '--confirm-group','role:a']
        self.assertNotEqual(self.call(*args).returncode,0)
        self.assertEqual(self.call(*args,'--confirm-group','role:b').returncode,0)
        self.assertTrue((self.dest/'review.json').exists())

    def test_nested_reference_edit_invalidates_release(self):
        import shutil
        local=self.root/'html-tool-design'
        shutil.copytree(H,local)
        ref=local/'references'/'nested'/'rule.md'
        ref.parent.mkdir(parents=True)
        ref.write_text('v1')
        self.gate=local/'scripts/release.py'
        self.inspect(0,'--trusted')
        ref.write_text('v2')
        self.rejected()

    def test_repository_table_padding(self):
        self.src.write_bytes((H.parent/'technical-table-design/assets/example.html').read_bytes())
        r=self.inspect(0,'--trusted','--expected-rows','4')
        items=r['layout']['groups'][0]['items']
        self.assertEqual(len(items),4)
        self.assertEqual(items[0]['cells'][0]['top'],8)

    def test_wrapped_table_measures_padding_separately(self):
        from playwright.sync_api import sync_playwright
        import release
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=release.browser_path())
            page=browser.new_page(offline=True)
            page.set_content('<style>td{padding:8px;font:14px/18px sans-serif}</style>'
                             '<table><tbody><tr><td>A</td></tr><tr><td>B<br>C</td></tr>'
                             '<tr><td>D</td></tr></tbody></table>')
            def measure():
                return page.evaluate((H/'scripts/layout-review.js').read_text(encoding='utf8'),
                                     dict(svg=False,palette=[],tol=.5))
            result=measure()
            self.assertFalse(result['errors'])
            rows=result['groups'][0]['items']
            self.assertGreater(rows[1]['cells'][0]['textHeight'],rows[0]['cells'][0]['textHeight'])
            page.locator('td').nth(1).evaluate("e=>e.style.paddingTop='16px'")
            self.assertTrue(any('padding' in error for error in measure()['errors']))
            browser.close()

    def test_short_checkbox_columns_do_not_pool_manual_reviews(self):
        self.svg_input(''.join(
            f'<rect x="{x}" y="{y-11}" width="12" height="12" '
            f'fill="none" stroke="var(--color-gray)"/>'
            f'<text x="{x+18}" y="{y}">Row</text>'
            for x in [8,120] for y in [22,52]))
        r=self.inspect(0,'--trusted','--expected-rows','4')
        self.assertEqual(r['manualGroups'],['checkbox:12#1','checkbox:12#2'])
        self.rejected()
