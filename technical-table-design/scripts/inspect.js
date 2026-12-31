cfg => [...document.querySelectorAll('table,[role=grid]')].map(t=>{
 const tableType=t.getAttribute('data-table-type');
 const out={tableType,name:t.getAttribute('aria-label')||t.id||'table',columns:[],issues:[],incomplete:[],pending:0};
 const issue=(id,message)=>out.issues.push({id,severity:cfg.policy[id],message});
 // Validate the declaration even on hidden tabs. Never infer a type from cell contents.
 const visible=!!t.getClientRects().length;
 if(!cfg.tableTypes.includes(tableType)){
   const got=tableType===null?'missing':JSON.stringify(tableType);
   issue('TYPE','data-table-type: expected '+cfg.tableTypes.join(' or ')+', got '+got);
   if(!visible)out.hidden=true;
   return out;
 }
 if(!visible)return null;
 const style=e=>getComputedStyle(e), rect=e=>e.getBoundingClientRect(), tol=cfg.tolerancePx;
 const matrix=tableType==='matrix', native=t.localName==='table';
 const grid=native?[]:[...t.querySelectorAll('[role=row]')];
 const heads=native?[...(t.tHead?.rows[0]?.cells||[])]:[...(grid[0]?.children||[])];
 const body=native?[...t.tBodies].flatMap(b=>[...b.rows]):grid.slice(1);
 const rows=body.filter(r=>r.getClientRects().length).map(r=>({cells:[...(native?r.cells:r.children)]}));
 const labelOf=def=>matrix?(def.matrixLabel??def.label):def.label;
 if(matrix)inspectMatrix(t,heads,rows,issue,tol);
 out.visibleRows=rows.length;
 if(!heads.length)issue('COL','thead required');
 if(t.tHead?.rows.length>1||t.querySelector('[colspan],[rowspan]'))out.incomplete.push('merged or multi-level headers require review');
 const model=window.TechnicalTable?.model(t);
 if(!model?.widths)out.incomplete.push('full data and font measurements unavailable');
 out.sourceRows=model?.rows.length;
 if(model?.rows){
   const labels=new Map(Object.entries(cfg.states).filter(([k])=>k!=='value').map(([k,v])=>[labelOf(v),v]));
   if(t.dataset.tablePurpose==='state-transition'){
     const ids=heads.slice(1).map(h=>h.querySelector('[data-axis-id]')?.textContent.trim());
     const spec=model.options?.transition;
     const check=TransitionTable.check(spec,tableType,model.rows,ids);
     for(const err of check.errors)issue('TRANSITION',err);
     if(check.pending.length&&t.dataset.stage!=='draft')issue('FINAL','incomplete transitions');
     if(spec?.initialState!==t.dataset.initialState)issue('TRANSITION','initial state display mismatch');
   }
   // A sorted or filtered page must be a multiset subset of the full data.
   // Actions are UI controls, not record fields. Keep raw strings (including zeroes).
   const fields=heads.flatMap((h,i)=>h.dataset.columnType==='action'?[]:[i]);
   const counts=new Map();
   const keyOf=row=>JSON.stringify(fields.map(i=>String(row[i])));
   out.sourcePending=0;
   model.rows.forEach((row,n)=>{
     if(row.length!==heads.length)issue('COL','source row '+(n+1));
     const key=keyOf(row);
     counts.set(key,(counts.get(key)||0)+1);
     row.forEach((value,i)=>{
       const v=String(value??'').trim(),state=labels.get(v),k=heads[i]?.dataset.columnType;
       if(v===(matrix?cfg.states.missing.label:cfg.states.missing.matrixLabel))issue('DATA','wrong missing label for '+tableType);
       if(!v)issue('DATA','blank in source '+(n+1)+' / '+(i+1));
       else if(state&&!state.final)out.sourcePending++;
       else if(!state&&cfg.patterns[k]&&!new RegExp(cfg.patterns[k]).test(v))issue('COL','source '+(n+1)+' / '+(i+1));
       else if(state===cfg.states['empty-string']&&!['text','identifier'].includes(k))issue('COL','empty string in '+k);
     });
   });
   if(rows.length>model.rows.length)issue('DATA','more visible rows than source rows');
   for(const [n,r] of rows.entries()){
     const values=Array.from(r.cells,c=>c.dataset.state && c.dataset.state!=='value'
       ? c.textContent.trim() : c.dataset.source);
     // Missing source values are reported as incomplete by the cell checks.
     if(fields.some(i=>values[i]===undefined))continue;
     const key=keyOf(values), remaining=counts.get(key)||0;
     if(!remaining)issue('DATA','visible row '+(n+1)+' absent or overrepresented in source');
     else counts.set(key,remaining-1);
   }
   if(out.sourcePending&&t.dataset.stage!=='draft')issue('FINAL','pending in full data: '+out.sourcePending);
 }
 const ctx=document.createElement('canvas').getContext('2d');
 const measure=(el,v)=>{
   const s=style(el);
   ctx.font=s.fontWeight+' '+s.fontSize+' '+s.fontFamily;
   return ctx.measureText(v).width;
 };
 const face=s=>s.split(',')[0].trim().replace(/["']/g,'').toLowerCase();
 const mono=face(style(t).getPropertyValue('--font-mono'));
 const numeric={};
 for(const [k,v] of Object.entries(cfg.patterns))numeric[k]=new RegExp(v);
 const range=document.createRange();
 const padding=c=>parseFloat(style(c).paddingLeft)+parseFloat(style(c).paddingRight);
 for(const r of rows)if(r.cells.length!==heads.length)issue('COL','cell count mismatch');
 for(const [i,h] of heads.entries()){
   const k=h.dataset.columnType, name=h.textContent.trim(), rule=cfg.columns[k];
   if(!name||(native?h.localName!=='th':h.getAttribute('role')!=='columnheader')||!Object.hasOwn(cfg.columns,k)){issue('COL','column '+(i+1)+' unknown type / header');continue}
   if(native&&h.scope!=='col')issue('COL',name+' requires scope=col');
   if(!parseFloat(style(h).borderBottomWidth)||style(h).borderBottomColor==='rgba(0, 0, 0, 0)')issue('LINE',name);
   const cells=rows.map(r=>r.cells[i]).filter(Boolean), width=rect(h).width;
   const headerID=matrix&&i?h.querySelector('[data-axis-id]'):null;
   const headerName=matrix&&i?h.querySelector('[data-axis-name]'):null;
   const headerWidth=headerName?Math.max(headerID?measure(headerID,headerID.textContent):0,
     t.dataset.angle==='60'?0:measure(headerName,headerName.textContent)):measure(h,name);
   let needed=headerWidth+padding(h),axis=null;
   const sample=cells.find(c=>!c.dataset.state||c.dataset.state==='value');
   if(model && sample && k!=='action'){
     let left=0,right=0;
     for(const v of new Set(model.rows.map(r=>String(r[i])))){
       if(k==='decimal'&&numeric.decimal.test(v)){
         const j=v.indexOf('.');
         left=Math.max(left,measure(sample,j<0?v:v.slice(0,j)));
         right=Math.max(right,measure(sample,j<0?'':v.slice(j)));
       }else needed=Math.max(needed,measure(sample,v)+padding(sample));
     }
     needed=Math.max(needed,left+right+padding(sample));
   }
   for(const [n,c] of [h,...cells].entries()){
     const at=name+' / '+n,s=style(c),v=c.textContent.trim(),state=c.dataset.state||'value';
     const align=matrix&&(!n||i&&k==='identifier')?'center':rule.align;
     if(s.textAlign!==align)issue('ALIGN',at+' '+s.textAlign);
     if(s.whiteSpace!=='nowrap'||c.querySelector('br'))issue('WRAP',at);
     if((n||!headerName)&&c.scrollWidth>c.clientWidth+tol)issue('WIDTH',at+' overflow');
     if(!n)continue;
     if(c.dataset.columnType && c.dataset.columnType!==k)issue('COL',at+' mixed');
     if(!native && !(matrix&&i===0) && c.getAttribute('role')!=='gridcell')issue('COL',at+' missing gridcell role');
     if(!Object.hasOwn(cfg.states,state)){issue('DATA',at+' unknown state');continue}
     const def=cfg.states[state];
     const control=c.querySelector('button,select,input,textarea,a[href]');
     const value=control?.value??v;
     if(!String(value).trim() && !(k==='action'&&control?.getAttribute('aria-label')))issue('DATA',at+' blank');
     if(control)needed=Math.max(needed,rect(control).width+padding(c));
     if(state!=='value'){
       if(v!==labelOf(def))issue('DATA',at+' expected '+labelOf(def));
       if(!def.final){
         out.pending++;
         if(t.dataset.stage!=='draft')issue('FINAL',at+' '+state);
       }
       if(def.tone){
         const expected=s.getPropertyValue('--color-'+def.tone).trim();
         ctx.fillStyle=expected;const color=ctx.fillStyle;
         ctx.fillStyle=s.color;
         if(!expected||color!==ctx.fillStyle)issue('DATA',at+' state color');
       }
       if(state==='empty-string'&&!['text','identifier'].includes(k))issue('COL',at+' string in '+k);
       continue;
     }
     if(Object.values(cfg.states).some(d=>labelOf(d)===v||d.label===v))issue('DATA',at+' state required');
     if(k==='action'){
       if(!control||!(v||control.getAttribute('aria-label')))issue('COL',at+' accessible action required');
       continue;
     }
     if(numeric[k]&&!numeric[k].test(value))issue('COL',at+' nonstandard or mixed number');
     if(rule.mono && (!mono||face(style(control||c).fontFamily)!==mono))issue('ALIGN',at+' mono');
     if(!control)needed=Math.max(needed,measure(c,v)+padding(c));
     const source=c.dataset.source;
     if(source===undefined)out.noSource=(out.noSource||0)+1;
     else if(control?value!==source:c.textContent!==source)issue('DATA',at+' source mismatch');
     if(!control){
       range.selectNodeContents(c);
       const selection=getSelection();
       selection.removeAllRanges();selection.addRange(range);
       if(source!==undefined && selection.toString()!==source)issue('DATA',at+' selection mismatch');
       selection.removeAllRanges();
     }
     if(!control&&v){
       const walker=document.createTreeWalker(c,NodeFilter.SHOW_TEXT);
       const first=walker.nextNode();
       if(!first)continue;
       range.selectNodeContents(c);
       const parts=[...range.getClientRects()].filter(b=>b.width>0);
       if(!parts.length){issue('WIDTH',at+' invisible');continue}
       let x=align==='right'?parts.at(-1).right:align==='left'?parts[0].left:(parts[0].left+parts.at(-1).right)/2;
       if(k==='decimal'){
         if(first.data!==v){out.incomplete.push('decimal markup '+at);continue}
         range.setStart(first,0);range.setEnd(first,v.includes('.')?v.indexOf('.'):v.length);
         x=range.getBoundingClientRect().right;
       }
       if(axis!==null && Math.abs(x-axis)>tol)issue('ALIGN',at+' axis');
       if(axis===null)axis=x;
     }
   }
   const extra=+(width-needed).toFixed(2);
   if(extra < -tol)issue('WIDTH',name+' short '+extra);
   if(extra>tol)issue('EXCESS',name+' +'+extra+'px');
   out.columns.push({name,type:k,width,needed:+needed.toFixed(2),extra});
 }
 if(out.noSource)out.incomplete.push('missing source values: '+out.noSource);
 if(!rows.length)out.incomplete.push('no visible rows');
 if(out.pending||out.sourcePending)issue('PENDING','draft only: '+Math.max(out.pending,out.sourcePending||0));

 return out;
}).filter(Boolean)
