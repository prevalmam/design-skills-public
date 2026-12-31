async ({cfg,types,mode})=>{
  const errors=[], groups=new Map(), root=document.documentElement;
  const style=e=>getComputedStyle(e), tol=cfg.runtime.tolerancePx;
  const issue=(check,msg)=>errors.push([check,msg]);
  const visible=e=>e.getClientRects().length && style(e).visibility!=='hidden';
  const get=k=>style(root).getPropertyValue(k).trim();
  const face=s=>s.split(',')[0].trim().replace(/['"]/g,'').toLowerCase();
  const mono=face(get('--font-mono')), body=face(get('--font-body'));
  if(mode==='standard'){
    for(const family of ['Noto Sans JP','Noto Sans Mono']){
      try{
        const loaded=await document.fonts.load('14px "'+family+'"',family.endsWith('JP')?'あ':'0');
        if(!loaded.length)throw Error('missing');
      }catch{issue('typography','font load '+family)}
    }
  }
  if(document.fonts.size && mode==='light')issue('typography','embedded font in light mode');
  for(const e of [root, document.body]){
    if(!e)continue;
    if(e.scrollWidth>innerWidth+tol || e.scrollHeight>innerHeight+tol)
      issue('viewport',e.localName+' overflow '+e.scrollWidth+'x'+e.scrollHeight);
    if(style(e).overflowX==='scroll'||style(e).overflowY==='scroll')
      issue('viewport',e.localName+' forced scroll');
  }
  const sizes=cfg.tokens.sizes.map(k=>parseFloat(get(k)));
  const colors=new Set();
  const probe=document.createElement('span');
  root.append(probe);
  for(const k of cfg.palette){
    probe.style.setProperty('color',get(k),'important');
    colors.add(style(probe).color);
  }
  probe.remove();
  const se=document.scrollingElement;
  if(se.scrollWidth>innerWidth || se.scrollHeight>innerHeight)
    issue('viewport','document '+se.scrollWidth+'x'+se.scrollHeight);
  for(const e of document.querySelectorAll('body,body *')){
    if(!visible(e))continue;
    const s=style(e),key=e.id||e.localName;
    const text=[...e.childNodes].some(n=>n.nodeType===3 && n.textContent.trim())||e.matches('input,select,textarea');
    if(e!==document.body && !e.matches('input,textarea,select') &&
        (s.overflowY==='hidden' || s.overflowY==='clip') && e.scrollHeight>e.clientHeight+1 && e.textContent.trim())
      issue('viewport',key+' vertically clipped content');
    if(text){
      const numeric=e.closest(cfg.selectors.mono);
      if(face(s.fontFamily)!==(numeric?mono:body))issue('typography',key+' '+s.fontFamily);
      if(!sizes.includes(parseFloat(s.fontSize)))issue('typography',key+' '+s.fontSize);
      if(!colors.has(s.color))issue('palette',key+' '+s.color);
    }
    if(s.backgroundColor!=='rgba(0, 0, 0, 0)'&&!colors.has(s.backgroundColor))
      issue('palette',key+' background '+s.backgroundColor);
    if(!e.matches(cfg.selectors.controls))continue;
    const k=e.dataset.uiType;
    if(!Object.hasOwn(types,k)){issue('components',key+' missing or unknown data-ui-type');continue}
    const r=e.getBoundingClientRect();
    if(!groups.has(k))groups.set(k,[]);
    groups.get(k).push([r.width,r.height]);
    if(!r.width||!r.height)issue('viewport',k+' zero size');
    let x=true,y=true;
    for(let a=e.parentElement;a && a!==root;a=a.parentElement){
      const st=style(a),b=a.getBoundingClientRect();
      if(['scroll','auto'].includes(st.overflowX)&&a.scrollWidth>a.clientWidth)x=false;
      if(['scroll','auto'].includes(st.overflowY)&&a.scrollHeight>a.clientHeight)y=false;
      if(x&&['hidden','clip'].includes(st.overflowX)&&(r.left<b.left-tol||r.right>b.right+tol))issue('viewport',k+' clipped X');
      if(y&&['hidden','clip'].includes(st.overflowY)&&(r.top<b.top-tol||r.bottom>b.bottom+tol))issue('viewport',k+' clipped Y');
    }
    if(x&&(r.left< -tol||r.right>innerWidth+tol)||y&&(r.top< -tol||r.bottom>innerHeight+tol))
      issue('viewport',k+' offscreen');
  }
  const components=[], sameSize=new Map();
  for(const [type,description] of Object.entries(types)){
    const list=groups.get(type)||[],first=list[0];
    const mismatch=first && [0,1].some(i=>Math.max(...list.map(v=>v[i]))-Math.min(...list.map(v=>v[i]))>tol);
    if(mismatch)issue('equalSize',type+' '+JSON.stringify(list.slice(0,5)));
    if(first&&!mismatch){
      const k=first.join('x');
      if(!sameSize.has(k))sameSize.set(k,[]);
      sameSize.get(k).push(type);
    }
    components.push({type,description,count:list.length,dimensions:[...new Set(list.map(v=>v.join('x')))]});
  }
  return {viewport:[innerWidth,innerHeight],typeCount:components.length,
    elementCount:components.reduce((s,c)=>s+c.count,0),components,
    singleUse:components.filter(c=>c.count===1).map(c=>c.type),
    unused:components.filter(c=>!c.count).map(c=>c.type),
    sameSize:[...sameSize.values()].filter(v=>v.length>1),errors};
}
