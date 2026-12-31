// Called inside the standalone SVG document. Measure hit regions, not guide paths.
function svgTables(cfg) {
  const selector = '[role=table],[role=grid],[data-table-type]';
  const text = e => [...e.querySelectorAll('text')].map(t=>t.textContent.trim()).join(' ').trim();
  const type = e => e?.getAttribute('data-column-type');
  const tol = cfg.tolerancePx;
  return [...document.querySelectorAll(selector)].map((table,index) => {
    const kind = table.dataset.tableType, matrix = kind==='matrix';
    const name = table.getAttribute('aria-label') || document.getElementById(table.getAttribute('aria-labelledby'))?.textContent ||
                 table.querySelector(':scope > title')?.textContent;
    const issues = [], incomplete = [], probes = [];
    const issue = (id,message) => issues.push({id,severity:cfg.policy[id],message});
    if (!name?.trim()) issue('COL','missing accessible name');
    if (!table.matches('[role=table],[role=grid]') || !cfg.tableTypes.includes(kind))
      issue('TYPE','expected table/grid role and data-table-type record or matrix');
    const rows = [...table.querySelectorAll('[role=row]')].filter(r=>r.closest(selector)===table)
      .map(r=>[...r.querySelectorAll(':scope > [role=columnheader],:scope > [role=rowheader],:scope > [role=cell],:scope > [role=gridcell]')]);
    const [headers=[], ...body] = rows, sizes = new Map(), angles = new Set();
    if (!body.length || headers.length < (matrix ? 2 : 1)) issue('COL','missing headers or rows');
    const angle = node => {
      const m=table.getScreenCTM().inverse().multiply(node.getScreenCTM());
      return Math.round(Math.atan2(m.b,m.a)*180/Math.PI);
    };
    headers.forEach((h,i)=>{
      if (!h.matches('[role=columnheader]') || !text(h)) issue('COL','missing column name '+(i+1));
      if (matrix && i) {
        const id=h.querySelector('[data-axis-id]');
        angles.add(angle(h.querySelector('[data-axis-name]') || h.querySelector('text') || h));
        if (id && angle(id)!==0) issue('MATRIX','axis ID must be horizontal');
      }
    });
    if (angles.size>1 || [...angles].some(a=>![0,-60].includes(a))) issue('MATRIX','inconsistent column angles');
    body.forEach((row,r)=>{
      if (row.length!==headers.length) issue('COL','row '+(r+1)+' length');
      row.forEach((cell,c)=>{
        const pos='row '+(r+1)+' column '+(c+1), value=text(cell);
        if (!value || Object.values(cfg.states).some(state=>!state.final &&
            [state.label,state.matrixLabel].includes(value))) issue('DATA',pos+' empty or pending');
        if (matrix && c===0) {
          if (!cell.matches('[role=rowheader]')) issue('MATRIX',pos+' needs rowheader');
          return;
        }
        if (!cell.matches('[role=cell],[role=gridcell]')) issue('COL',pos+' needs cell');
        const col=type(cell)||type(headers[c]);
        if (!Object.hasOwn(cfg.columns,col) || (type(headers[c]) && type(headers[c])!==col))
          issue('COL',pos+' invalid column type');
        if (Object.hasOwn(cfg.patterns,col) && !cell.dataset.state && !new RegExp(cfg.patterns[col]).test(value))
          issue('DATA',pos+' invalid '+col);
        const hit=cell.querySelector('.hit,[data-cell-box]');
        if (hit) {
          const b=hit.getBoundingClientRect();
          for (const t of cell.querySelectorAll('text')) {
            const a=t.getBoundingClientRect();
            if (a.left<b.left-tol || a.top<b.top-tol || a.right>b.right+tol || a.bottom>b.bottom+tol)
              issue('WIDTH',pos+' text outside cell');
          }
        }
        if (!matrix) return;
        if (!hit || !headers[c] || cell.tabIndex<0) {
          issue('GUIDE',pos+' needs a focusable cell and hit region');
          return;
        }
        const {width,height}=hit.getBoundingClientRect();
        if (!sizes.has(col)) sizes.set(col,{width,height});
        const ref=sizes.get(col);
        if (!width || !height || Math.abs(width-ref.width)>tol || Math.abs(height-ref.height)>tol)
          issue('MATRIX',pos+' unequal cell size');
        probes.push({r,c});
      });
    });
    if (table.dataset.tablePurpose==='state-transition') {
      try {
        const spec=JSON.parse(table.dataset.transition);
        const result=TransitionTable.check(spec,kind,body.map(row=>row.map(e=>e.dataset.value??text(e))),
                                            headers.slice(1).map(h=>h.dataset.trigger));
        if (spec.initialState!==table.dataset.initialState || !result.canFinalize)
          issue('TRANSITION','initial state, pending or invalid transition '+result.errors.join(', '));
      } catch {issue('TRANSITION','invalid data-transition');}
    }
    return {name:name||'table '+(index+1),tableType:kind,issues,incomplete,probes,
            rows:body.length,columns:headers.length,sizes:Object.fromEntries(sizes)};
  });
}

function svgGuide(cell) {
  const visible = e => e && e.checkVisibility({opacityProperty:true,visibilityProperty:true}) &&
    e.getClientRects().length && (getComputedStyle(e).fill!=='none' || getComputedStyle(e).stroke!=='none');
  const table=cell.closest('[role=table],[role=grid]'), row=cell.closest('[role=row]');
  const headers=table.querySelector('[role=row]').querySelectorAll('[role=columnheader]');
  const col=[...row.querySelectorAll('[role=cell],[role=gridcell]')].indexOf(cell);
  const target=[row.querySelector('[role=rowheader]'),headers[col+1],cell];
  const marks=[...table.querySelectorAll('.active,.focus,[data-axis-active]')].filter(visible);
  if (marks.length!==3 || !target.every(e=>marks.some(m=>e?.contains(m)))) return 'axis highlighting';
  const hit = cell.querySelector('.hit,[data-cell-box]').getBoundingClientRect();
  for (const [which,needed] of [['horizontal',col>0],['vertical',row!==table.querySelectorAll('[role=row]')[1]]]) {
    const line=cell.querySelector('.guide.'+which);
    if (Boolean(visible(line))!==needed) return which+' guide';
    if (needed) {
      const b=line.getBoundingClientRect(), horizontal=which==='horizontal';
      const head=target[horizontal?0:1].getBoundingClientRect();
      if (horizontal ? b.width<=b.height || b.left>head.right+8 || b.right<hit.left-8 :
                       b.height<=b.width || b.top>head.bottom+8 || b.bottom<hit.top-8)
        return which+' guide length';
    }
  }
  return '';
}
