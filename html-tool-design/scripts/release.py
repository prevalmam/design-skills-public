"""Local design review. Only inspect trusted sources. No automatic publishing."""
import argparse, hashlib, io, json, os, re, sys, tempfile
from pathlib import Path
from datetime import datetime, timezone

D=Path(__file__).resolve().parent
H=D.parent
def digest(data):
    return hashlib.sha256(data).hexdigest()
def sha(p):
    return digest(p.read_bytes())
def save(p,data):
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def policy():
    files = [H/'REVIEW.md']
    for base in (H, H.parent/'technical-table-design'):
        if not base.exists():
            continue
        files.append(base/'SKILL.md')
        for directory in ('assets', 'scripts', 'references'):
            files.extend(f for f in sorted((base/directory).rglob('*'))
                         if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc')
    return {p.relative_to(H.parent).as_posix():sha(p) for p in files}
def browser_path():
    path=Path(os.getenv('PROGRAMFILES','C:/Program Files'))/'Google/Chrome/Application/chrome.exe'
    if path.exists():os.environ.setdefault('HTML_CHECK_CHROMIUM',str(path))
    return os.getenv('HTML_CHECK_CHROMIUM')
def render(src,folder,report):
    from playwright.sync_api import sync_playwright
    from PIL import Image
    from validate import validate
    from bs4 import BeautifulSoup
    svg=src.suffix.lower()=='.svg'
    text=src.read_text(encoding='utf-8-sig')
    exe=browser_path()
    result=validate(src)
    report['validation']=result
    if result['status']=='INCOMPLETE':raise RuntimeError(result['incomplete'])
    if result['status']!='PASS':report['errors'].append('common validation failed')
    if svg:
        import xml.etree.ElementTree as ET
        root=ET.fromstring(text)
        if root.tag!='{http://www.w3.org/2000/svg}svg':raise ValueError('not an SVG')
        vb=root.get('viewBox','').replace(',',' ').split()
        wh=[round(float(root.get(k,vb[i+2]).removesuffix('px'))) for i,k in enumerate(('width','height'))]
        if any(e.tag.split('}')[-1] in ('script','foreignObject','animate','animateTransform','set') or
               any(k.split('}')[-1].startswith('on') or (k.endswith('href') and not v.startswith(('#','data:'))) for k,v in e.attrib.items()) for e in root.iter()):
            raise ValueError('active/external SVG unsupported')
    else:
        soup=BeautifulSoup(text,'html5lib')
        wh=[int(soup.find('meta',attrs={'name':'ui-min-'+k})['content']) for k in ('width','height')]
    if min(wh)<1 or max(wh)>16384 or wh[0]*wh[1]>32000000:raise ValueError('invalid page dimensions')
    css=(H/'assets/design-tokens.css').read_text(encoding='utf-8')
    palette=re.findall(r'--color-[\w-]+:\s*(#[\da-fA-F]{6})',css)
    cfg=json.loads((H/'assets/rules.json').read_text(encoding='utf-8'))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=exe)
        try:
            page=browser.new_page(viewport=dict(zip(('width','height'),wh)),offline=True,service_workers='block')
            page.set_default_timeout(12000)
            url='https://check.invalid/'
            csp="default-src 'none'; style-src 'unsafe-inline'; font-src data:; img-src data: blob:; form-action 'none'"
            if not svg:csp+="; script-src 'unsafe-inline' 'unsafe-eval' blob: data:"
            def route(r):
                if r.request.url==url and r.request.is_navigation_request():
                    r.fulfill(body=text,content_type=('image/svg+xml' if svg else 'text/html')+'; charset=utf-8',headers={'Content-Security-Policy':csp})
                else:
                    report['errors'].append('external request')
                    r.abort()
            page.route('**/*',route)
            page.on('pageerror',lambda e:report['errors'].append(str(e)[:160]))
            page.goto(url)
            page.evaluate('document.fonts.ready')
            layout=page.evaluate((D/'layout-review.js').read_text(encoding='utf-8'),dict(svg=svg,palette=palette,tol=cfg['runtime']['tolerancePx']))
            report['layout']=layout
            report['errors'].extend(layout['errors'])
            preview=folder/'preview.png'
            page.screenshot(path=str(preview),animations='disabled')
            with Image.open(preview) as im:
                if list(im.size)!=wh or im.convert('L').getextrema()[0]==im.convert('L').getextrema()[1]:raise ValueError('blank or wrong dimensions')
                im.thumbnail((840,1200))
                im.save(folder/'overview.png')
        finally:browser.close()

def compare(raw,fmt,preview):
    from PIL import Image,ImageChops,ImageStat
    ref=Image.open(preview).convert('RGB')
    if fmt=='pdf':
        import pymupdf as fitz
        with fitz.open(stream=raw,filetype='pdf') as doc:
            if len(doc)!=1:raise ValueError('provide a single source page per PDF')
            pix=doc[0].get_pixmap(alpha=False)
            got=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
    else:
        im=Image.open(io.BytesIO(raw))
        if im.format!=('JPEG' if fmt in ('jpg','jpeg') else 'PNG') or getattr(im,'n_frames',1)!=1:raise ValueError('format or frame mismatch')
        im.load()
        got=im.convert('RGB')
        if 'A' in im.getbands() and im.getchannel('A').getextrema()[0]!=255:raise ValueError('unexpected transparency')
    if got.size!=ref.size:raise ValueError('wrong dimensions')
    delta=ImageChops.difference(ref,got)
    mae=max(ImageStat.Stat(delta).mean)
    if mae>(3 if fmt in ('jpg','jpeg') else 0):raise ValueError('pixel mismatch '+str(mae))
    return dict(size=got.size,meanAbsoluteError=mae)
def export(fmt,src,preview):
    from PIL import Image
    if fmt==src.suffix[1:].lower():return src.read_bytes()
    if fmt=='png':return preview.read_bytes()
    im=Image.open(preview).convert('RGB')
    if fmt in ('jpg','jpeg'):
        buf=io.BytesIO()
        im.save(buf,'JPEG',quality=96,subsampling=0)
        return buf.getvalue()
    if fmt=='pdf':
        import pymupdf as fitz
        with fitz.open() as doc:
            page=doc.new_page(width=im.width,height=im.height)
            page.insert_image(page.rect,stream=preview.read_bytes())
            return doc.tobytes(no_new_id=True)
    raise ValueError('unsupported format '+fmt)
def check_coverage(a, report):
    layout=report['layout']
    report['warnings']=layout['warnings']
    report['manualGroups']=sorted({item['name'] for item in layout['manual']})
    ids=layout['rowIds']
    items=[item for group in layout['groups'] for item in group['items']]
    report['measuredRows']=len(set(ids))
    report['expectedRows']=a.expected_rows
    if layout['incomplete']:
        raise ValueError(layout['incomplete'])
    if (len(set(ids))!=len(ids) or sorted(ids)!=sorted(row['id'] for row in items)
            or len({row['anchor'] for row in items})!=len(ids)):
        raise ValueError('not all source anchors measured exactly once')
    if a.require_list or ids or a.expected_rows is not None or a.expected_ids:
        if not a.expected_rows or a.expected_rows<1:
            raise ValueError('supply --expected-rows from the source data')
        if len(ids)!=a.expected_rows:
            raise ValueError('incomplete list coverage; verify data-review-group')
    if a.expected_ids:
        path=a.expected_ids.resolve()
        data=path.read_bytes()
        expected=json.loads(data)
        report['identitySource']={'path':str(path),'sha256':digest(data)}
        if not isinstance(expected,list) or sorted(expected)!=sorted(ids):
            raise ValueError('row IDs differ from original data')


def inspect(a):
    folder=a.audit.resolve()
    folder.mkdir(parents=True,exist_ok=False)
    src=a.source.resolve()
    r=dict(status='INCOMPLETE',time=datetime.now(timezone.utc).isoformat(),source=str(src),errors=[],outputs={},manual=['visual hierarchy','spacing and legibility','content and grouping','diagram contacts','interactive states if applicable'])
    try:
        r['policy']=policy()
        r['sha256']=sha(src)
        ext=src.suffix[1:].lower()
        if ext not in ('html','svg'):raise ValueError('HTML/SVG source required for export checks')
        if not a.trusted:raise ValueError('trusted local input required')
        render(src,folder,r)
        preview=folder/'preview.png'
        r['evidence']={name:sha(folder/name) for name in ('preview.png','overview.png')}
        check_coverage(a,r)
        for fmt in (a.formats or ext).split(','):
            raw=export(fmt,src,preview)
            stats={} if fmt==ext else compare(raw,fmt,preview)
            r['outputs'][fmt]=dict(sha256=digest(raw),**stats)
        if sha(src)!=r['sha256'] or policy()!=r['policy']:raise ValueError('input changed during inspection')
        r['status']='FAIL' if r['errors'] else 'PASS'
    except Exception as ex:r['incomplete']=str(ex)[:800]
    p=folder/'audit.json'
    save(p,r)
    print(r['status'],r.get('incomplete',''),r['errors'][:5],sha(p))
    return {'PASS':0,'FAIL':1,'INCOMPLETE':2}[r['status']]
def release(a):
    folder=a.audit.resolve()
    p=folder/'audit.json'
    data=p.read_bytes()
    r=json.loads(data)
    src=Path(r['source'])
    if r['status']!='PASS' or r['errors'] or digest(data)!=a.reviewed or not a.notes.strip():raise ValueError('PASS and visual review of this exact audit required')
    if set(a.confirm_group)!=set(r['manualGroups']):
        raise ValueError('record visual review with --confirm-group for each manual group')
    source=r.get('identitySource')
    if source and sha(Path(source['path']))!=source['sha256']:
        raise ValueError('expected IDs changed; inspect again')
    if policy()!=r['policy'] or sha(src)!=r['sha256']:raise ValueError('source or policy changed; inspect again')
    for name,h in r['evidence'].items():
        if sha(folder/name)!=h:raise ValueError('preview changed')
    receipt=folder/'release-receipt.json'
    if receipt.exists():raise ValueError('audit already used; inspect again')
    dest=a.dest.resolve()
    if dest.exists():raise ValueError('choose a new output directory')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage=Path(tmp)/'bundle'
        stage.mkdir()
        for fmt,info in r['outputs'].items():
            raw=export(fmt,src,folder/'preview.png')
            if digest(raw)!=info['sha256']:raise ValueError('output changed; inspect again')
            out=stage/(src.stem+'.'+fmt)
            out.write_bytes(raw)
            if sha(out)!=info['sha256']:raise IOError('write mismatch')
        (stage/'audit.json').write_bytes(data)
        save(stage/'review.json',dict(time=datetime.now(timezone.utc).isoformat(),reviewed=a.reviewed,notes=a.notes,confirmedGroups=a.confirm_group))
        stage.rename(dest)
    save(receipt,dict(destination=str(dest),audit=a.reviewed))
    print('RELEASED',dest)
    return 0
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(required=True)
    i=sub.add_parser('inspect')
    i.add_argument('source',type=Path)
    i.add_argument('audit',type=Path)
    i.add_argument('--formats')
    i.add_argument('--trusted',action='store_true')
    i.add_argument('--require-list',action='store_true')
    i.add_argument('--expected-rows',type=int)
    i.add_argument('--expected-ids',type=Path)
    i.set_defaults(fn=inspect)
    r=sub.add_parser('release')
    r.add_argument('audit',type=Path)
    r.add_argument('dest',type=Path)
    r.add_argument('--reviewed',required=True)
    r.add_argument('--notes',required=True)
    r.add_argument('--confirm-group',action='append',default=[])
    r.set_defaults(fn=release)
    args=parser.parse_args()
    try:sys.exit(args.fn(args))
    except Exception as ex:print('BLOCKED',ex);sys.exit(2)
