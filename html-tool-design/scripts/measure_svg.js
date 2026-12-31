async cfg => {
  const root = document.documentElement, errors = [], incomplete = [], texts = [];
  if (!(root instanceof SVGSVGElement)) throw Error("SVG document unavailable");
  if (getComputedStyle(root).opacity!=='1' || getComputedStyle(root).filter!=='none')
    errors.push(['palette','svg derived paint']);
  const family = s => s.split(",")[0].trim().replace(/["']/g, "");
  const fonts = cfg.families.map(family);
  if (cfg.standard) {
    for (const f of fonts) {
      const faces = [...document.fonts].filter(face => family(face.family) === f);
      const loads = await Promise.allSettled(faces.map(face => face.load()));
      if (!faces.length || loads.some(x => x.status !== "fulfilled"))
        errors.push(["typography", "font not loaded: " + f]);
    }
  }
  await document.fonts.ready;
  const colors = new Set(cfg.palette.map(hex => {
    const rgb = hex.slice(1).match(/../g).map(x => parseInt(x,16));
    return 'rgb(' + rgb.join(', ') + ')';
  }));
  const sizes = new Set(cfg.sizes.map(parseFloat)), tol = cfg.tolerance;
  const v = root.getBoundingClientRect(), box = root.viewBox.baseVal;
  const inverse = root.getScreenCTM().inverse();
  let shapes = 0;
  function outside(a, b) {
    return a.left < b.left-tol || a.top < b.top-tol || a.right > b.right+tol || a.bottom > b.bottom+tol;
  }
  for (const [i,e] of [...root.querySelectorAll('*')].entries()) {
    if (!(e instanceof SVGGraphicsElement) || e.closest('defs,marker,pattern,clipPath,mask,symbol')) continue;
    const s = getComputedStyle(e);
    if (!e.getClientRects().length || s.visibility !== 'visible') continue;
    const tag = e.localName, label = tag + (e.id ? '#'+e.id : '['+i+']');
    if ([s.opacity,s.fillOpacity,s.strokeOpacity].some(x => Number(x)!==1) ||
        s.filter !== 'none' || s.mixBlendMode !== 'normal')
      errors.push(['palette',label+' derived paint']);
    if (e instanceof SVGTextContentElement && [...e.childNodes].some(n=>n.nodeType===3 && n.textContent.trim())) {
      const f = family(s.fontFamily);
      if (!fonts.includes(f) || (e.closest(cfg.mono) && f!==fonts[1]) || !sizes.has(parseFloat(s.fontSize)))
        errors.push(['typography',label+' '+f+' '+s.fontSize]);
    }
    if (!(e instanceof SVGTextContentElement || e instanceof SVGGeometryElement ||
          tag==='image' || tag==='use')) continue;
    if (tag !== 'image' && tag !== 'use') {
      for (const k of ['fill','stroke']) {
        if (!colors.has(s[k]) && s[k] !== 'none' && s[k] !== 'rgba(0, 0, 0, 0)')
          errors.push(['palette',label+' '+k+' '+s[k]]);
      }
    }
    if (tag==='tspan' || tag==='textPath') continue;
    if (s.fill==='none' && s.stroke==='none' && tag!=='image' && tag!=='use') continue;
    shapes++;
    const r = e.getBoundingClientRect();
    const thick = s.stroke==='none' ? 0 : parseFloat(s.strokeWidth)/2;
    const m = e.getScreenCTM(), a = inverse.multiply(m);
    // Element bounds in both root units and the actual viewport (including transforms).
    const b = e.getBBox();
    const extent = matrix => {
      const pts = [b.x,b.x+b.width].flatMap(x => [b.y,b.y+b.height].map(y =>
        new DOMPoint(x,y).matrixTransform(matrix)));
      const xx = pts.map(p=>p.x), yy = pts.map(p=>p.y);
      const dx = thick*Math.hypot(matrix.a,matrix.c), dy = thick*Math.hypot(matrix.b,matrix.d);
      return {left:Math.min(...xx)-dx,right:Math.max(...xx)+dx,
              top:Math.min(...yy)-dy,bottom:Math.max(...yy)+dy};
    };
    if (outside(extent(m),v) || (box.width && outside(extent(a),box)))
      errors.push(['svgBounds',label+' outside SVG']);
    if (tag==='text' && e.textContent.trim() && r.width && r.height)
      texts.push({r,label:label+' '+e.textContent.trim().slice(0,32)});
  }
  texts.sort((a,b)=>a.r.left-b.r.left);
  let overlaps = 0;
  for (let i=0;i<texts.length;i++) {
    const {r,label} = texts[i];
    for (let j=i+1;j<texts.length && texts[j].r.left < r.right-tol;j++) {
      const q = texts[j].r;
      if (Math.min(q.bottom,r.bottom)-Math.max(q.top,r.top)>tol && ++overlaps<=50)
        errors.push(['svgOverlap',label+' / '+texts[j].label]);
    }
  }
  if (!shapes) incomplete.push("no visible SVG geometry");
  return {errors,incomplete,width:v.width,height:v.height,shapes,textCount:texts.length,overlaps,
          tableCount:document.querySelectorAll('[role=table],[role=grid],[data-table-type]').length};
}
