"""Build both supported renderings from the same data."""
import json
from html import escape
from fixture import ROOT, read, example

def matrix(grid=False,short=False):
    assets=ROOT/'assets'
    rules=json.loads(read(assets/'table-rules.json'))
    states=['S01','S02','S03']
    rows=[['S01','S02','–','S03'],['S02','S03','S01','–'],['S03','S01','S02','S02']]
    triggers=['T01','T02','T03']
    names=['OPEN','STOP','NEXT' if short else '確認画面を開いて手続きスタート']
    spec={'initialState':'S02','states':states,'triggers':triggers}
    def tag(tagname,attrs,content):
        return f'<{tagname} {attrs}>{content}</{tagname}>'
    def cell(role,attrs,content):
        if grid:
            return tag('div',f'role="{role}" '+attrs,content)
        if role=='gridcell':
            return tag('td',attrs,content)
        scope='col' if role=='columnheader' else 'row'
        return tag('th',f'scope="{scope}" '+attrs,content)
    def row(cells):
        return tag('div','role="row"',cells) if grid else '<tr>'+cells+'</tr>'
    header=cell('columnheader','data-column-type="identifier"','現在状態')
    for key,name in zip(triggers,names):
        header+=cell('columnheader','data-column-type="identifier"',
            f'<span data-axis-name>{escape(name)}</span><span data-axis-id>{key}</span>')
    body=''
    for values in rows:
        cells=cell('rowheader',f'data-source="{values[0]}"',values[0])
        for v in values[1:]:
            cells+=cell('gridcell',f'data-source="{v}"',v)
        body+=row(cells)
    contents=row(header)+body if grid else '<thead>'+row(header)+'</thead><tbody>'+body+'</tbody>'
    table=tag('div' if grid else 'table', ('role="grid" ' if grid else '')+
        'data-table-type="matrix" data-table-purpose="state-transition" aria-label="状態遷移表"',contents)
    prefix=example().split('<main>')[0].replace('</style>\n<script id="ui-components"',read(assets/'matrix.css')+'</style>\n<script id="ui-components"')
    prefix=prefix.replace('main{overflow:auto;max-height:80vh}',"""main{overflow:auto;max-height:90vh}
h1{font-size:var(--font-size-large)}
#initial{font-family:var(--font-mono)}
section{max-width:40em;overflow:auto}""")
    scripts='\n'.join(read(assets/f) for f in ['table-layout.js','matrix.js','state-transition.js'])
    return prefix.replace('技術表の例','状態遷移表の例')+f"""<main><h1>状態遷移表</h1>
<p>初期状態 <span data-ui-role="id" id="initial"></span>　　– 遷移なし　　? 未記入</p>
<section>{table}</section></main>
<script>
{scripts}
const rules={json.dumps(rules,ensure_ascii=False)};
const transition={json.dumps(spec)};
const rows={json.dumps(rows,ensure_ascii=False)};
const root=document.querySelector('[data-table-type]');
document.getElementById('initial').textContent=transition.initialState;
root.dataset.initialState=transition.initialState;
TechnicalTable.prepare(root,rules,rows,{{transition}});
</script></html>
"""

if __name__=='__main__':
    (ROOT/'assets/matrix-example.html').write_text(matrix(),encoding='utf8',newline='\n')
