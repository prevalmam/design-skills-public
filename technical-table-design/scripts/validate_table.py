"""Standalone technical table audit and shared Playwright page check."""
import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if os.getenv('LOCALAPPDATA'):
    sys.path.insert(0, str(Path(os.environ['LOCALAPPDATA'])/'html-tool-design/deps-v1'))


def read(path):
    return path.read_text(encoding='utf-8-sig')


def inspect_page(page):
    cfg = json.loads(read(ROOT/'assets/table-rules.json'))
    script = read(ROOT/'scripts/inspect.js')
    # Use the repository's checks independently of the implementation embedded by the page.
    matrix = read(ROOT/'scripts/matrix-check.js')
    transitions = read(ROOT/'assets/state-transition.js')
    script = "cfg=>{"+matrix+"\n"+transitions+"\nreturn ("+script+")(cfg)}"
    reports = []
    # Only opt-in local preview controls, never blanket-click the page.
    tabs = page.locator('button[type=button][data-table-preview]')
    count = tabs.count()
    for i in range(max(1,count)):
        if count:
            tabs.nth(i).click()
        page.wait_for_function("document.fonts.status==='loaded'")
        page.evaluate("() => document.fonts.ready.then(()=>new Promise(r=>requestAnimationFrame(()=>r(1))))")
        inspected = page.evaluate(script,cfg)
        # Only rendered tables participate in the name and width checks below.
        results = [r for r in inspected if not r.get('hidden')]
        # Match computed accessible names, including caption and aria-labelledby.
        name = re.compile(r'\S')
        tables = page.get_by_role('table', name=name)
        for role in ('grid','treegrid'):
            tables = tables.or_(page.get_by_role(role, name=name))
        named = tables.evaluate_all(
            """els => [...document.querySelectorAll('table,[role=grid]')].filter(t=>t.getClientRects().length)
                .map(t=>els.includes(t))""")
        for j,r in enumerate(results):
            if j >= len(named) or not named[j]:
                r['issues'].append(dict(id='COL',severity=cfg['policy']['COL'],message='table accessible name required'))
        if not inspected:
            results=[dict(name='table',columns=[],issues=[],incomplete=['no visible table'])]
        if page.locator('input[type=search][data-table-filter]').count()==1:
            search=page.locator('input[type=search][data-table-filter]')
            original=search.input_value()
            search.fill('__no_match_check_162__')
            page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>r(1)))")
            after=page.evaluate("""()=>[...document.querySelectorAll('table,[role=grid]')].filter(t=>t.getClientRects().length)
                .map(t=>[...(t.tHead?.rows[0]?.cells||t.querySelector('[role=row]')?.children||[])].map(h=>h.getBoundingClientRect().width))""")
            for j,r in enumerate(results):
                if any(item['id']=='TYPE' for item in r['issues']):
                    continue
                widths=[c['width'] for c in r['columns']]
                r['filteredWidths']=after[j] if j<len(after) else []
                if len(r['filteredWidths'])!=len(widths) or any(abs(x-y)>cfg['tolerancePx'] for x,y in zip(widths,r['filteredWidths'])):
                    r['issues'].append(dict(id='WIDTH',severity=cfg['policy']['WIDTH'],message='filter changed widths'))
            search.fill(original)
        results.extend(r for r in inspected if r.get('hidden'))
        for r in results:
            r['canFinalize'] = not (r['incomplete'] or r.get('pending') or r.get('sourcePending')
                                    or any(item['severity']=='error' for item in r['issues']))
        reports.extend(results)
    return reports


def inspect_svg_page(page):
    """Check declared SVG tables and exercise CSS :hover and :focus without clicks."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    cfg = json.loads(read(ROOT/'assets/table-rules.json'))
    script = read(ROOT/'scripts/inspect-svg.js')
    transitions = read(ROOT/'assets/state-transition.js')
    reports = page.evaluate("cfg=>{"+transitions+"\n"+script+"\nreturn svgTables(cfg)}", cfg)
    guide = "cell=>{"+script+"\nreturn svgGuide(cell)}"
    tables = page.locator('[role=table],[role=grid],[data-table-type]')
    for index, report in enumerate(reports):
        table = tables.nth(index)
        probes = report.pop('probes')
        for mode in ('hover', 'focus'):
            if mode == 'focus':
                page.mouse.move(0, 0)
            for probe in probes:
                r, c = probe['r'], probe['c']
                cell = table.locator('[role=row]').nth(r+1).locator('[role=cell],[role=gridcell]').nth(c-1)
                try:
                    if mode == 'hover':
                        cell.locator('.hit,[data-cell-box]').first.hover(timeout=1500)
                    else:
                        cell.focus(timeout=1500)
                    reason = cell.evaluate(guide)
                    if reason:
                        report['issues'].append(dict(id='GUIDE', severity=cfg['policy']['GUIDE'],
                            message=f"{mode} row {r+1} column {c+1} {reason}"))
                except PlaywrightTimeout:
                    report['incomplete'].append(f"{mode} row {r+1} column {c+1} unreachable")
                    break
        if probes:
            page.evaluate("document.activeElement?.blur()")
        report['canFinalize'] = not (report['incomplete'] or any(i['severity']=='error' for i in report['issues']))
    return reports


def validate(path):
    if path.suffix.lower()=='.svg':
        import runpy
        shared=ROOT.parent/'html-tool-design/scripts/validate.py'
        result=runpy.run_path(str(shared))['validate'](path)
        tables=[t for sample in result.get('measurements',[]) for t in sample.get('tables',[])]
        if not tables and result['status']=='PASS':
            result['status']='INCOMPLETE'
            result['incomplete'].append('no SVG table')
        result['tables']=tables
        result['errors']=result.get('summary',{}).get('errors',0)
        return result
    from playwright.sync_api import sync_playwright
    text=read(path)
    problems=[]
    samples=[]
    with sync_playwright() as pw:
        opts={}
        exe=os.getenv('HTML_CHECK_CHROMIUM')
        if not exe and not Path(pw.chromium.executable_path).exists() and os.getenv('LOCALAPPDATA'):
            paths=sorted((Path(os.environ['LOCALAPPDATA'])/'ms-playwright').glob('chromium_headless_shell-*/*/chrome-headless-shell.exe'))
            if paths:
                exe=str(paths[-1])
        if exe:
            opts['executable_path']=exe
        browser=pw.chromium.launch(**opts)
        try:
            page=browser.new_page(offline=True,service_workers='block')
            page.set_default_timeout(8000)
            page.on('pageerror',lambda e:problems.append(str(e)))
            page.route('**/*',lambda r:r.fulfill(content_type='text/html; charset=utf-8',body=text) if r.request.url=='https://check.invalid/' else r.abort())
            page.goto('https://check.invalid/')
            samples=inspect_page(page)
        finally:
            browser.close()
    problems.extend(x for r in samples for x in r['incomplete'])
    errors=[x for r in samples for x in r['issues'] if x['severity']=='error']
    return dict(status='INCOMPLETE' if problems else 'FAIL' if errors else 'PASS',
                tables=samples,incomplete=problems,errors=len(errors))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('html',type=Path,metavar='HTML_OR_SVG')
    parser.add_argument('-o','--output',type=Path)
    args=parser.parse_args()
    if args.output and (args.output.suffix.lower()!='.json' or args.output.resolve()==args.html.resolve() or args.output.resolve().is_relative_to(ROOT.parent)):
        parser.error('choose a separate JSON file outside skills')
    try:
        report=validate(args.html)
    except Exception as exc:
        report=dict(status='INCOMPLETE',incomplete=[str(exc)[:500]])
    data=json.dumps(report,ensure_ascii=False,indent=2)+'\n'
    if args.output:
        args.output.write_text(data,encoding='utf8',newline='\n')
    sys.stdout.buffer.write(data.encode('utf8'))
    sys.exit({'PASS':0,'FAIL':1,'INCOMPLETE':2}[report['status']])
