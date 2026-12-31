async ({svg,palette,tol})=>{
 const errors=[], issue=m=>errors.push(m), root=document.documentElement;
 const $$=s=>Array.from(document.querySelectorAll(s)), style=e=>getComputedStyle(e);
 const warnings=[], incomplete=[], manual=[], groups=new Map(), sizes=new Set(), fonts=new Set(), boxes=[], observed=[];
 const add=(key,row)=>{
   if(!groups.has(key))groups.set(key,[]);
   groups.get(key).push(row);
 };
 const check=(name,values)=>{
   if(values.length>1 && Math.max(...values)-Math.min(...values)>tol)issue(name+' mismatch '+values.join(', '));
 };
 const canvas=document.createElementNS('http://www.w3.org/1999/xhtml','canvas'), ctx=canvas.getContext('2d');
 const normalize=c=>{ctx.fillStyle=c;return ctx.fillStyle.toLowerCase()};
 const colors=new Set(palette.map(normalize));
 const face=e=>style(e).fontFamily.split(',')[0].replace(/['"]/g,'').trim();
 const visible=e=>style(e).visibility!=='hidden' && e.getClientRects().length;
 const explicit=$$('[data-review-group]').filter(visible);

 const scale=svg?root.getScreenCTM().a:1;
 async function measureSvg(){
   const vb=root.viewBox.baseVal;
   if(!vb.width || !vb.height || !scale)throw Error('SVG needs viewBox');
   for(const e of $$('text,tspan').filter(visible)){
     const s=style(e),f=face(e);
     sizes.add(parseFloat(s.fontSize));fonts.add(f);
     if(root.dataset.uiMode==='light')continue;
     if(!['Noto Sans JP','Noto Sans Mono'].includes(f))issue('font '+f);
     if(!e.textContent.trim())continue;
     if(!(await document.fonts.load(s.fontWeight+' '+s.fontSize+' "'+f+'"',e.textContent)).length)issue('font not embedded '+f);
   }
   await document.fonts.ready;
   if(sizes.size>3)issue('font sizes > 3');


   for(const e of $$('text,tspan,path,rect,circle,line,polygon,polyline,ellipse,use,image').filter(visible)){
     const s=style(e),b=e.getBoundingClientRect();
     for(const c of [s.fill,s.stroke])if(c!=='none'&&!colors.has(normalize(c)))issue('palette '+c);
     if(b.left < -tol || b.top < -tol || b.right>innerWidth+tol || b.bottom>innerHeight+tol)issue('outside page '+e.localName+' '+e.textContent.slice(0,30));
     if(e.localName==='text'){
       const m=ctx; m.font=s.fontWeight+' '+s.fontSize+' '+s.fontFamily;
       const metrics=m.measureText(e.textContent);
       let top=b.top,bottom=b.bottom;
       if(!e.getScreenCTM().b && !e.getScreenCTM().c && e.getNumberOfChars()){
         const p=e.getStartPositionOfChar(0).matrixTransform(e.getScreenCTM());
         top=p.y-metrics.actualBoundingBoxAscent*e.getScreenCTM().d;
         bottom=p.y+metrics.actualBoundingBoxDescent*e.getScreenCTM().d;
       }
       boxes.push({node:e,x:b.left,r:b.right,top,bottom,t:e.textContent});
     }
   }
 }
 function checkOverlaps(){
   for(const [i,a] of boxes.entries())for(const b of boxes.slice(i+1)){
     if(Math.min(a.r,b.r)-Math.max(a.x,b.x)>tol && Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>tol)
       issue('text overlap '+a.t+' / '+b.t);
   }
 }

 // Collect the source anchors first. A checkbox and its label identify one row.
 const candidates=[], owners=new Map(), checkboxGroups=new Map();
 const path=e=>{
   const parts=[];
   for(let n=e;n && n!==root;n=n.parentElement)
     parts.unshift(n.localName+':'+Array.prototype.indexOf.call(n.parentElement.children,n));
   return parts.join('/');
 };
 function candidate(anchor, nodes, group, data){
   const row={anchor,nodes,group,data,marks:[],idGroups:[]};
   for(const node of nodes){
     if(owners.has(node))incomplete.push('ambiguous row anchor '+path(node));
     owners.set(node,row);
   }
   candidates.push(row);
 }
 function findCheckboxes(){
   for(const e of $$('rect').filter(visible)){
     const b=e.getBoundingClientRect(),s=style(e);
     if(Math.abs(b.width-b.height)>tol || !b.width || s.stroke==='none' ||
        !['none','#ffffff'].includes(s.fill==='none'?'none':normalize(s.fill)))continue;
     const label=boxes.filter(a=>a.x>=b.right-tol && a.x-b.right<=2*b.width &&
       Math.abs((a.top+a.bottom)/2-(b.top+b.bottom)/2)<b.height*.65).sort((a,b)=>a.x-b.x)[0];
     if(!label)continue;
     candidate(e,[e,label.node],'checkbox:'+b.width/scale,{
       column:Math.round(b.left/scale),top:b.top/scale,labelTop:label.top/scale,
       gap:(label.x-b.right)/scale
     });
   }
   // Index every group touched by a checkbox or its label. A group shared
   // by multiple rows is a layout container, not a row container.
   for(const row of candidates)for(const node of row.nodes){
     for(let g=node.parentElement;g && g!==root;g=g.parentElement){
       if(g.localName!=='g')continue;
       if(!checkboxGroups.has(g))checkboxGroups.set(g,new Set());
       checkboxGroups.get(g).add(row);
     }
   }
 }
 function cellMetrics(cell){
   const s=style(cell), top=parseFloat(s.paddingTop), bottom=parseFloat(s.paddingBottom);
   const range=document.createRange();
   range.selectNodeContents(cell);
   const lines=[...range.getClientRects()].filter(r=>r.height && r.width);
   const textHeight=lines.length?Math.max(...lines.map(r=>r.bottom))-Math.min(...lines.map(r=>r.top)):0;
   return {top,bottom,textHeight,contentHeight:cell.scrollHeight-top-bottom};
 }
 function findTables(){
   for(const table of $$('table').filter(visible)){
     for(const body of table.tBodies){
       const tbody=path(body);
       let previous=null;
       for(const [rowOrder,row] of Array.from(body.rows).filter(visible).entries()){
         const cells=Array.from(row.cells).filter(visible).map(cellMetrics);
         const b=row.getBoundingClientRect();
         // Physical row starts are checked before role markers split the table.
         if(previous && b.top-previous.top<=tol)
           issue('overlapping row starts '+path(previous.row)+' / '+path(row));
         previous={top:b.top,row};
         candidate(row,[row],'table:'+tbody,{top:b.top,height:b.height,cells,tbody,rowOrder,
           spans:Array.from(row.cells).some(c=>c.rowSpan!==1)});
       }
     }
   }
 }
 function singleCheckboxRow(group){
   const rows=checkboxGroups.get(group);
   if(rows?.size!==1)return null;
   const [row]=rows;
   return row.nodes.every(n=>group.contains(n))?row:null;
 }
 const matchingRows=mark=>candidates.filter(r=>r.nodes.some(n=>n.contains(mark)||mark.contains(n)));
 function explicitColumnGroups(){
   const bands=new Map();
   if(!svg)return new Set();
   // Evaluate independent markers before attaching any, so DOM order cannot
   // change whether a separate explicit column has more than one row.
   for(const mark of explicit){
     if(matchingRows(mark).length)continue;
     const b=mark.getBoundingClientRect();
     if(b.height<=tol)continue;
     for(let g=mark.parentElement;g && g!==root;g=g.parentElement){
       if(g.localName!=='g' || checkboxGroups.has(g))continue;
       const [top,bottom]=bands.get(g)??[-Infinity,Infinity];
       bands.set(g,[Math.max(top,b.top),Math.min(bottom,b.bottom)]);
     }
   }
   return new Set([...bands].filter(([, [top,bottom]])=>top>=bottom-tol).map(([g])=>g));
 }
 function sharesCheckboxBand(mark,explicitColumns){
   if(!svg)return false;
   const b=mark.getBoundingClientRect();
   if(!b.height)return false;
   for(let g=mark.parentElement;g && g!==root;g=g.parentElement){
     // A separate branch containing distinct explicit rows is not a
     // checkbox's row, even when a shared ancestor has only one checkbox.
     if(explicitColumns.has(g))return false;
     const row=singleCheckboxRow(g);
     if(!row)continue;
     const a=row.anchor.getBoundingClientRect();
     if(Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>tol)return true;
   }
   return false;
 }
 function bindSvgGroupIds(){
   for(const g of $$('g[data-review-id]').filter(visible)){
     const rows=candidates.filter(r=>r.nodes.some(n=>g.contains(n)));
     if(!rows.length)continue;
     if(rows.length!==1 || !rows[0].nodes.every(n=>g.contains(n)))
       incomplete.push('mark a single row ID at '+path(g));
     else rows[0].idGroups.push(g);
   }
 }
 function applyExplicit(){
   const explicitColumns=explicitColumnGroups();
   for(const mark of explicit){
     const matches=matchingRows(mark);
     if(matches.length>1){
       incomplete.push('mark a single row at '+path(mark));
     }else if(matches.length===1){
       matches[0].marks.push(mark);
     }else if(sharesCheckboxBand(mark,explicitColumns)){
       incomplete.push('ambiguous SVG row marker '+path(mark)+
         '; mark the row container, checkbox, or its label');
     }else{
       candidate(mark,[mark],null,{top:mark.getBoundingClientRect().top/scale});
       owners.get(mark).marks.push(mark);
     }
   }
 }
 function indexRows(){
   const seen=new Set();
   for(const {anchor,nodes,group,data,marks,idGroups} of candidates){
     const roles=new Set(marks.map(m=>m.dataset.reviewGroup.trim()));
     const keys=new Set([...nodes,...marks,...idGroups].map(n=>n.dataset.reviewId?.trim()).filter(Boolean));
     if(keys.size>1 || roles.size>1 || roles.has(''))incomplete.push('conflicting row attributes '+path(anchor));
     const id=[...keys][0] || path(anchor);
     if(seen.has(id))incomplete.push('ambiguous row identity '+id);
     seen.add(id);
     const name=marks.length?'role:'+marks[0].dataset.reviewGroup:group;
     if(marks.length && (group || marks.length>1))
       warnings.push({id,preferred:name,ignored:group || 'duplicate marker'});
     add(name,{...data,id,anchor:path(anchor),origin:group});
   }
   return [...seen];
 }
 function checkTable(name,rows){
   // Compare padding by column. Wrapped text may change row height legitimately.
   const baseline=rows[0].cells;
   const buckets=new Map();
   for(const r of rows){
     if(r.spans || !r.cells.length || r.cells.length!==baseline.length){
       manual.push({name,reason:'irregular cells',id:r.id});
       continue;
     }
     r.cells.forEach((cell,i)=>{
       for(const key of ['top','bottom'])check(name+' padding '+key+' '+i,[cell[key],baseline[i][key]]);
     });
     const content=Math.round(Math.max(...r.cells.map(c=>c.textHeight)));
     if(!buckets.has(content))buckets.set(content,[]);
     buckets.get(content).push(r.height);
   }
   for(const values of buckets.values())check(name+' equal-content heights',values);
 }
 function measureGroup(name,items){
   const pitches=[],gaps=[],columns=new Map(),sections=[];
   const table=items.every(r=>r.cells);
   if(table)checkTable(name,items);
   for(const row of items){
     const column=row.column??0;
     if(!columns.has(column))columns.set(column,[]);
     columns.get(column).push(row);
     if(row.gap!==undefined)gaps.push(row.gap);
   }
   for(const [column,rows] of columns){
     rows.sort(table
       ? (a,b)=>a.tbody.localeCompare(b.tbody) || a.rowOrder-b.rowOrder
       : (a,b)=>a.top-b.top);
     let start=0, sectionGaps=[];
     function finish(end){
       const ids=rows.slice(start,end).map(r=>r.id);
       sections.push({column,ids});
       if(table)check(name+' row gap (section '+sections.length+')',sectionGaps);
       sectionGaps=[];
       start=end;
     }
     for(let i=1;i<rows.length;i++){
       const prev=rows[i-1],next=rows[i];
       const tableBreak=table && (prev.tbody!==next.tbody || prev.rowOrder+1!==next.rowOrder);
       const svgBreak=prev.column!==undefined && boxes.some(b=>Math.abs(b.x/scale-column)<5 &&
           b.top/scale>prev.top && b.bottom/scale<next.top);
       if(tableBreak || svgBreak){
         finish(i);
         continue;
       }
       const d=next.top-prev.top;
       // A zero whitespace gap can be valid; a coincident row start cannot.
       if(!svg && !table && d<=tol)issue(name+' overlapping row starts '+prev.id+' / '+next.id);
       const pitch=table?d-prev.height:d;
       pitches.push(pitch);
       if(table)sectionGaps.push(pitch);
       if(prev.labelTop!==undefined && Math.abs(next.labelTop-prev.labelTop-d)>2)
         issue('label alignment '+column);
     }
     finish(rows.length);
   }
   if(!table)check(name+' pitch',pitches);
   check(name+' label gap',gaps);
   // Equal-role gaps are compared across columns, but a short section
   // still needs its own review even when another column has enough rows.
   sections.forEach(({ids},index)=>{
     if(ids.length<3)manual.push({
       name:sections.length===1?name:name+'#'+(index+1),ids,
       reason:'fewer than two comparable intervals'
     });
   });
   observed.push({name,rows:items.length,items,sections,pitches,gaps});
 }
 if(svg){
   await measureSvg();
   checkOverlaps();
   findCheckboxes();
 }else findTables();
 applyExplicit();
 if(svg)bindSvgGroupIds();
 const rowIds=indexRows();
 for(const [name,items] of groups)measureGroup(name,items);
 return {errors:[...new Set(errors)],warnings,incomplete,manual,rowIds,
         sizes:[...sizes],fonts:[...fonts],textCount:boxes.length,groups:observed};
}
