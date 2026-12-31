// Pass the full unfiltered display strings, including rows on other pages.
window.TechnicalTable = (() => {
  const models = new WeakMap();
  function prepare(table, rules, rows, options={}) {
    models.get(table)?.controller.abort();
    const controller=new AbortController(), signal=controller.signal;
    const matrix=table.dataset.tableType==='matrix';
    const native=table.localName==='table';
    const grid=native?[]:[...table.querySelectorAll('[role="row"]')];
    const heads=native?[...table.tHead.rows[0].cells]:[...grid[0].children];
    const rendered=native?[...table.tBodies].flatMap(b=>Array.from(b.rows,r=>[...r.cells])):
      grid.slice(1).map(r=>[...r.children]);
    const cols = heads.map(h => h.dataset.columnType);
    for (const row of rendered) {
      row.forEach((td,i) => {
        const type = cols[i], state = rules.states[td.dataset.state || 'value'];
        td.dataset.columnType = type;
        delete td.dataset.tone;
        if(td.dataset.uiRole==='number'||td.dataset.uiRole==='id')delete td.dataset.uiRole;
        if (state?.tone) td.dataset.tone = state.tone;
        if (rules.columns[type]?.mono && !state?.tone)
          td.dataset.uiRole = type==='identifier'?'id':'number';
      });
    }
    const model = {rows, widths:null, controller, options};
    const refresh=matrix?TechnicalMatrix.bind(table,heads,rendered,signal):null;
    models.set(table,model);
    function fit() {
      if(models.get(table)!==model) return;
      const ctx = document.createElement('canvas').getContext('2d');
      const names=[];
      const widths = heads.map((h,i) => {
        const cells = rendered.map(r=>r[i]).filter(Boolean);
        const sample = cells.find(c=>!c.dataset.tone);
        const body = getComputedStyle(table), hd=getComputedStyle(h);
        const measure = (font,text) => {
          ctx.font=font.fontWeight+' '+font.fontSize+' '+font.fontFamily;
          return ctx.measureText(text).width;
        };
        const font=sample? getComputedStyle(sample):{
          fontSize:body.fontSize, fontWeight:body.fontWeight,
          fontFamily: rules.columns[cols[i]]?.mono?body.getPropertyValue('--font-mono'):body.fontFamily
        };
        const values=new Set(rows.map(r=>String(r[i])));
        let left=0,right=0,max=0;
        for(const v of values){
          if(cols[i]==='decimal' && new RegExp(rules.patterns.decimal).test(v)){
            const j=v.indexOf('.');
            left=Math.max(left,measure(font,j<0?v:v.slice(0,j)));
            right=Math.max(right,measure(font,j<0?'':v.slice(j)));
          }else max=Math.max(max,measure(font,v));
        }
        for(const c of cells){
          if(c.dataset.tone)max=Math.max(max,measure(getComputedStyle(c),c.innerText));
          if(c.firstElementChild && !c.firstElementChild.hasAttribute('data-axis-guide') && !c.firstElementChild.hasAttribute("data-decimal-spacer"))max=Math.max(max,c.firstElementChild.getBoundingClientRect().width);
          if(cols[i]==='decimal' && !c.dataset.tone){
            const v=c.textContent,j=v.indexOf('.');
            let spacer=c.querySelector('[data-decimal-spacer]');
            if(!spacer){
              spacer=document.createElement('span');
              spacer.dataset.decimalSpacer='';
              spacer.setAttribute('aria-hidden','true');
              spacer.style.display='inline-block';
              c.append(spacer);
            }
            spacer.style.width=Math.max(0,right-measure(font,j<0?'':v.slice(j)))+'px';
          }
        }
        const pad=parseFloat(hd.paddingLeft)+parseFloat(hd.paddingRight);
        const name=matrix&&i?h.querySelector('[data-axis-name]'):null;
        const id=name?h.querySelector('[data-axis-id]'):null;
        if(id)id.dataset.uiRole='id';
        names[i]=Math.ceil((name?measure(getComputedStyle(name),name.textContent):measure(hd,h.textContent))+pad);
        const label=name?(id?measure(getComputedStyle(id),id.textContent):0):measure(hd,h.textContent);
        const width=Math.ceil(Math.max(max,left+right,label)+pad);
        h.style.width=width+'px';
        return width;
      });
      if(matrix){
        model.widths=TechnicalMatrix.fit(table,heads,widths,names);
        refresh();
        return;
      }
      table.style.width=widths.reduce((a,b)=>a+b,0)+'px';
      model.widths=widths;
    }
    fit();
    document.fonts.ready.then(fit);
    if(matrix){
      let width=table.parentElement.clientWidth;
      const resize=new ResizeObserver(()=>{
        if(width!==table.parentElement.clientWidth){width=table.parentElement.clientWidth;fit()}
      });
      resize.observe(table.parentElement);
      signal.addEventListener('abort',()=>resize.disconnect(),{once:true});
    }
    return model;
  }
  // Verify the full data set, including pages that have not been rendered.
  function checkRows(rules,cols,rows,kind="record"){
    const issues=[], states=new Map(Object.entries(rules.states).filter(([k])=>k!=='value').map(([k,v])=>[kind==="matrix"?(v.matrixLabel??v.label):v.label,[k,v]]));
    const patterns=cols.map(k=>rules.patterns[k]?new RegExp(rules.patterns[k]):null);
    if(!cols.length||cols.some(k=>!Object.hasOwn(rules.columns,k)))issues.push({code:'COL',row:0,col:0});
    rows.forEach((row,i)=>{
      if(row.length!==cols.length)issues.push({code:'COL',row:i+1,col:0});
      row.forEach((value,j)=>{
        const v=String(value??'').trim(),state=states.get(v);
        let code;
        if(!v)code='DATA';
        else if(v===rules.states.missing.matrixLabel || v===rules.states.missing.label)code='FINAL';
        else if(state){
          if(!state[1].final)code='FINAL';
          else if(state[0]==='empty-string'&&!['text','identifier'].includes(cols[j]))code='COL';
        }else if(patterns[j]&&!patterns[j].test(v))code='COL';
        if(code)issues.push({code,row:i+1,col:j+1});
      });
    });
    return {canFinalize:issues.length===0,issues};
  }
  return {prepare,checkRows,model:t=>models.get(t)};
})();
