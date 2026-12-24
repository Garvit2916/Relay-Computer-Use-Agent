request => {
  // Capture and commit share exactly the same definition of a visible control.
  const state = window.__relay ??= {doc:crypto.randomUUID(), ids:new WeakMap(), n:0};
  const controls=[];
  for (const el of document.querySelectorAll('button,a[href],[role=button],textarea,input')) {
    if (el.matches(':disabled,[aria-disabled=true],input[type=password],input[type=file]') ||
        el.closest('[inert],[hidden],[aria-hidden=true]') || !el.checkVisibility({opacityProperty:true,visibilityProperty:true})) continue;
    const box=el.getBoundingClientRect();
    const x=Math.round(box.x+box.width/2), y=Math.round(box.y+box.height/2);
    if (!box.width || !box.height || !el.contains(document.elementFromPoint(x,y))) continue;
    const kind=el.matches('textarea,input[type=search],input[type=text],input:not([type])')?'type':'click';
    if (kind==='type' && el.readOnly) continue;
    const name=(el.getAttribute('aria-label') || el.innerText || el.placeholder || el.title || '').trim().replace(/\s+/g,' ').slice(0,90);
    if (!name) continue;
    if (!state.ids.has(el)) state.ids.set(el,++state.n);
    const meta={doc:state.doc,id:state.ids.get(el),name,kind,x,y,w:Math.round(box.width),h:Math.round(box.height),
      href:el.getAttribute('href'),pressed:el.getAttribute('aria-pressed')};
    controls.push({meta,el});
    if (controls.length===60) break;
  }
  if (!request) return controls.map(c=>c.meta);
  // No await between the final hit test and dispatch. Never use an old coordinate blindly.
  const found=controls.find(c=>JSON.stringify(c.meta)===JSON.stringify(request.target));
  if (!found) return false;
  const {el,meta}=found;
  if (meta.kind==='click' && request.value===null) el.click();
  else if (meta.kind==='type' && typeof request.value==='string' && request.value.length<=120) {
    el.value=request.value;
    el.dispatchEvent(new Event('input',{bubbles:true}));
    el.dispatchEvent(new Event('change',{bubbles:true}));
  } else return false;
  return true;
}
