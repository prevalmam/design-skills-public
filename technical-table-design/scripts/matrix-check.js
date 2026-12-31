// Invoked only for matrices. Measure the rendered grid, not layout preferences.
function inspectMatrix(t,heads,rows,issue,tol){
  const box=e=>e.getBoundingClientRect();
  const widths=new Map(), heights=new Map(), angles=new Set();
  function same(map,k,value){
    if(!map.has(k))map.set(k,value);
    return Math.abs(map.get(k)-value)<=tol;
  }
  const rotation=e=>{
    const style=getComputedStyle(e), m=new DOMMatrix(style.transform);
    const rotate=style.rotate==='none'?0:parseFloat(style.rotate);
    return Math.round(Math.atan2(m.b,m.a)*180/Math.PI+rotate);
  };
  if(heads.length<2)issue('MATRIX','missing second axis');
  for(const h of heads.slice(1)){
    const name=h.querySelector('[data-axis-name]')||h;
    const id=h.querySelector('[data-axis-id]');
    const angle=rotation(name)+(name===h?0:rotation(h));
    if(![0,-60].includes(angle))issue('MATRIX','expected 0 or -60 degrees');
    if(id&&rotation(id)+rotation(h)!==0)issue('MATRIX','ID must stay horizontal');
    if(name!==h && !name.textContent.trim())issue('MATRIX','empty axis name');
    if(name!==h && t.hasAttribute('data-angle') && angle!==-Number(t.dataset.angle))
      issue('MATRIX','name differs from group angle');
    angles.add(angle);
  }
  if(angles.size>1)issue('MATRIX','mixed header angles');
  for(const row of rows){
    const header=row.cells[0];
    if(!header?.matches('th[scope="row"],[role="rowheader"]')||!header.textContent.trim())issue('MATRIX','row header required');
    for(const [i,c] of row.cells.entries()){
      if(!i||!heads[i])continue;
      const k=heads[i].dataset.columnType, b=box(c);
      if(!same(widths,k,b.width)||!same(heights,k,b.height))issue('MATRIX','unequal cell size for '+k);
    }
  }
  // Probe the farthest rendered point, both input paths, with no click or edit.
  const cells=rows.at(-1)?.cells, c=cells?.at(-1), h=heads.at(-1);
  if(!c||!h||cells.length<2)return;
  const backgrounds=rows.flatMap(r=>r.cells).map(el=>[el,getComputedStyle(el).backgroundColor]);
  for(const [start,end] of [['mouseover','mouseleave'],['focusin','focusout']]){
    c.dispatchEvent(new Event(start,{bubbles:true}));
    const active=[cells[0],h,c];
    if(active.some(el=>!el.hasAttribute('data-axis-active'))||t.querySelectorAll('[data-axis-active]').length!==3)
      issue('GUIDE',start+' requires both headers and one intersection');
    if(backgrounds.some(([el,color])=>!active.includes(el)&&getComputedStyle(el).backgroundColor!==color))
      issue('GUIDE',start+' highlighted unrelated cells');
    for(const [axis,length] of [['row',box(c).left-box(cells[0]).right],['column',box(c).top-box(h).bottom]]){
      const line=c.querySelector('[data-axis-guide="'+axis+'"]');
      if(length<=tol)continue;
      const b=line&&box(line), target=box(c), row=axis==='row';
      if(!b||!line.checkVisibility({opacityProperty:true,visibilityProperty:true})||
         getComputedStyle(line).backgroundColor==='rgba(0, 0, 0, 0)'||
         (row?b.height:b.width)<=0||Math.abs((row?b.width:b.height)-length)>tol||
         Math.abs(row?b.right-target.left:b.bottom-target.top)>tol||
         Math.abs(row?b.top-target.top-target.height/2:b.left-target.left-target.width/2)>tol)
        issue('GUIDE',start+' missing or incomplete '+axis+' guide');
    }
    (end==='mouseleave'?t:c).dispatchEvent(new Event(end,{bubbles:end!=='mouseleave'}));
  }
}
