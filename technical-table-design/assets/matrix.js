// Guide lines terminate at the selected cell. No row/column fills.
window.TechnicalMatrix = (() => {
  function bind(root, heads, rows, signal) {
    const points = new Map();
    for (const row of rows) row.slice(1).forEach((cell,j)=>{
      cell.dataset.matrixCell='';
      if (!cell.hasAttribute('tabindex')) cell.tabIndex=-1;
      points.set(cell,[row[0],heads[j+1]]);
    });
    const cells=[...points.keys()];
    if(cells.length && !cells.some(c=>c.tabIndex===0)) cells[0].tabIndex=0;
    let active;
    function clear(){
      root.querySelectorAll('[data-axis-guide]').forEach(g=>g.remove());
      root.querySelectorAll('[data-axis-active]').forEach(e=>delete e.dataset.axisActive);
      active=null;
    }
    signal.addEventListener('abort',clear,{once:true});
    function show(cell){
      clear();
      if(!points.has(cell))return;
      active=cell;
      const [row,col]=points.get(cell);
      for(const e of [row,col,cell]) e.dataset.axisActive='';
      const b=cell.getBoundingClientRect();
      function line(axis,dim,length){
        if(length<=0.5)return;
        const g=document.createElement('span');
        g.dataset.axisGuide=axis;
        g.setAttribute('aria-hidden','true');
        g.style[dim]=length+'px';
        cell.append(g);
      }
      line('row','width',b.left-row.getBoundingClientRect().right);
      line('column','height',b.top-col.getBoundingClientRect().bottom);
    }
    const point=e=>e.target.closest('[data-matrix-cell]');
    root.addEventListener('mouseover',e=>show(point(e)),{signal});
    root.addEventListener('mouseleave',()=>show(document.activeElement?.closest('[data-matrix-cell]')),{signal});
    root.addEventListener('focusin',e=>show(point(e)),{signal});
    root.addEventListener('focusout',clear,{signal});
    root.addEventListener('keydown',e=>{
      const cell=point(e);
      if(!cell||e.target!==cell||e.defaultPrevented)return;
      const offset={ArrowLeft:-1,ArrowRight:1,ArrowUp:1-heads.length,ArrowDown:heads.length-1}[e.key];
      if(!offset)return;
      const to=cells[cells.indexOf(cell)+offset];
      if(!to||(e.key==='ArrowLeft'||e.key==='ArrowRight')&&points.get(cell)[0]!==points.get(to)[0])return;
      e.preventDefault();
      cells.forEach(c=>c.tabIndex=c===to?0:-1);
      to.focus();
    },{signal});
    return ()=>{if(active)show(active)};
  }

  function fit(root,heads,base,names){
    // Size the data area first. Compare the complete header group with its available width.
    const maxima=new Map();
    const group=h=>h.dataset.columnType;
    heads.slice(1).forEach((h,i)=>maxima.set(group(h),Math.max(maxima.get(group(h))||0,base[i+1])));
    const widths=heads.map((h,i)=>i?maxima.get(group(h)):base[0]);
    const required=new Map(maxima);
    heads.slice(1).forEach((h,i)=>required.set(group(h),Math.max(required.get(group(h)),names[i+1])));
    const horizontal=heads.map((h,i)=>i?required.get(group(h)):base[0]);
    const sum=a=>a.reduce((x,y)=>x+y,0);
    const tilt=sum(horizontal)>root.parentElement.clientWidth && sum(horizontal)>sum(widths);
    root.dataset.angle=tilt?'60':'0';
    const final=tilt?widths:horizontal;
    heads.forEach((h,i)=>h.style.width=final[i]+'px');
    root.style.width=sum(final)+'px';
    let rise=0;
    for(const h of heads.slice(1)){
      const name=h.querySelector('[data-axis-name]');
      if(name&&tilt)rise=Math.max(rise,h.getBoundingClientRect().top-name.getBoundingClientRect().top);
    }
    root.style.marginTop=Math.ceil(rise)+'px';
    return final;
  }
  return {bind,fit};
})();
