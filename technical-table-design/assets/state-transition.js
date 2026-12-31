// State-specific checks. Row order never selects the initial state.
const TransitionTable = {
  check(spec,kind,rows,triggerIds=[]) {
    const errors=[],pending=[];
    const validIds=a=>Array.isArray(a)&&a.length>0&&a.every(id=>typeof id==='string'&&id.trim()===id&&id&&!['?','–','—','未記入','未決定','エラー'].includes(id))&&new Set(a).size===a.length;
    if(!validIds(spec?.states)||!validIds(spec?.triggers))return {canFinalize:false,errors:['invalid or duplicate axis IDs'],pending};
    const states=new Set(spec.states), triggers=new Set(spec.triggers), seen=new Set();
    if(!states.has(spec.initialState))errors.push('unknown or missing initialState');
    function add(from,event,to){
      const key=JSON.stringify([from,event]);
      if(!states.has(from)||!triggers.has(event)||seen.has(key))errors.push('invalid or duplicate transition '+key);
      seen.add(key);
      if(['?','未記入','未決定','エラー'].includes(to))pending.push(key);
      else if(to!=='–'&&!states.has(to))errors.push('unknown destination '+key);
    }
    if(kind==='matrix'){
      if(!validIds(triggerIds)||triggerIds.length!==triggers.size||triggerIds.some(id=>!triggers.has(id)))errors.push('trigger axis mismatch');
      for(const row of rows){
        if(row.length!==triggerIds.length+1)errors.push('row length');
        triggerIds.forEach((event,j)=>add(row[0],event,row[j+1]));
      }
    }else if(kind==='record'){
      for(const row of rows){
        if(row.length!==3)errors.push('expected from, trigger, to');
        add(...row);
      }
    }else errors.push('unknown table type');
    if(seen.size!==states.size*triggers.size)errors.push('incomplete state × trigger coverage');
    return {canFinalize:!errors.length&&!pending.length,errors,pending};
  }
};
