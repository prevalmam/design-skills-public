"""Build the offline example using the sibling HTML design tokens."""
from pathlib import Path
import json
from html import escape

ROOT=Path(__file__).resolve().parents[1]
def read(p):
    return p.read_text(encoding="utf8")

def example():
    assets=ROOT/"assets"
    tokens=read(ROOT.parent/"html-tool-design/assets/design-tokens.css")
    cfg=json.loads(read(assets/"table-rules.json"))
    shared=json.loads(read(ROOT.parent/'html-tool-design/assets/rules.json'))
    for line in tokens.splitlines():
        key=line.strip().split(':')[0]
        if key in shared['tokens']['lightFonts']:
            tokens=tokens.replace(line,'  '+key+': '+shared['tokens']['lightFonts'][key]+';')
    tokens=tokens.replace('}','  --ui-table-line: 1px;\n}')
    rows=[['0021','BasicRate','基本料','RW','-12.50'],['0022','ExtraRate','追加料','R','0'],['0023','DiscountRate','割引率','RW','1.235'],['0024','Notes','備考','R','—']]
    names=['ID','設定名','名称','権限','設定値']
    kinds=['integer','identifier','text','category','decimal']
    heads=''.join(f'<th scope="col" data-column-type="{k}">{n}</th>' for k,n in zip(kinds,names))
    body=''
    for r in rows:
        body+='<tr>'
        for value in r:
            attr='data-state="not-applicable"' if value=='—' else f'data-source="{escape(value)}"'
            body+=f'<td {attr}>{escape(value)}</td>'
        body+='</tr>'
    return f"""<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="ui-mode" content="light"><meta name="ui-rules-version" content="{shared['rulesVersion']}">
<meta name="ui-min-width" content="640"><meta name="ui-min-height" content="480">
<title>技術表の例</title>
<style id="design-tokens">{tokens}</style>
<style id="tool-style">
body{{margin:var(--space-16);font-family:var(--font-body);font-size:var(--font-size-medium);color:var(--color-black);background:var(--color-white)}}
main{{overflow:auto;max-height:80vh}}
{read(assets/'table-tokens.css')}
</style>
<script id="ui-components" type="application/json">{{}}</script>
<main><table data-table-type="record" aria-label="設定一覧">
<thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table></main>
<p>— は適用外</p>
<script>
{read(assets/'table-layout.js')}
TechnicalTable.prepare(document.querySelector('table'),{json.dumps({k:v for k,v in cfg.items() if not k.startswith('__')},ensure_ascii=False)},{json.dumps(rows,ensure_ascii=False)});
</script></html>
"""

if __name__=='__main__':
    (ROOT/'assets/example.html').write_text(example(),encoding='utf8',newline='\n')
