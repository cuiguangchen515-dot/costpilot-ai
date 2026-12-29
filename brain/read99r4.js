// Fixed read operation for lceda-pro invoke. No editor writes or project-supplied code.
let step = 'DOCUMENT';
try {
// Executed inside a fixed native99.js invocation. Only via fields leave the editor.
async function viaSource(activeKey) {
  try {
    const s = await eda.sys_FileManager.getDocumentSource();
    if (typeof s !== 'string' || !s.trim()) return {state:'UNAVAILABLE'};
    if (s.length > 32000000) return {state:'SIZE'};
    const [,uid] = JSON.parse(activeKey);
    const ids = new Set(), vias = [];
    let pcb = false, count = 0, bound = false;
    for (const line of s.replace(/^\uFEFF/,'').split(/\r?\n/)) {
      if (!line.trim()) continue;
      const cut = line.indexOf('||');
      if (cut < 1) return {state:'FORMAT'};
      const h = JSON.parse(line.slice(0,cut));
      const body = () => JSON.parse(line.slice(cut+2).replace(/\|$/,''));
      if (h.type === 'DOCHEAD') {
        const doc = body();
        pcb = doc.docType === 'PCB';
        if (pcb) {
          count++;
          bound = doc.uuid === uid;
        }
      } else if (pcb && h.type === 'DELETE_DOC') return {state:'DELETED'};
      else if (pcb && h.type === 'VIA') {
        if (!h.id || ids.has(h.id)) return {state:'HISTORY'};
        ids.add(h.id);
        const row = body();
        if (!row || typeof row !== 'object') return {state:'HISTORY'};
        vias.push([row.netName,row.centerX,row.centerY,row.holeDiameter,row.viaDiameter]);
      }
    }
    if (count !== 1) return {state:'PCB_COUNT'};
    return {state:bound?'BOUND':'UNBOUND',vias};
  } catch (_) { return {state:'SOURCE_ERROR'}; }
}


  const copper = async () => {
    try {
      const pours=await eda.pcb_PrimitivePour.getAll();
      const fills=await eda.pcb_PrimitivePoured.getAll();
      return pours.map(p=>{
        const matches=fills.filter(f=>f.getState_PourPrimitiveId()===p.getState_PrimitiveId());
        const regions=matches.reduce((sum,f)=>sum+f.getState_PourFills().length,0);
        return [p.getState_Layer(),p.getState_Net(),regions];
      }).sort((a,b)=>a[0]-b[0]);
    } catch (_) {return null;}
  };
  function signals(groups) {
    // Hints only. Never copy free text, paths, raw object IDs or user data.
    const hints={};
    const rules={connectivity:/连接性|断开|未连接|unrouted|disconnect|connectivity/i,
      gap:/间距|clearance|spacing/i,short:/短路|short.circuit/i,netlist:/网表|netlist/i,
      via:/过孔|\bvia\b/i,pad:/焊盘|\bpad\b/i,VCC:/\bVCC\b/i,GND:/\bGND\b/i,
      width:/线宽|track.width/i,outline:/板框|outline/i,pour:/覆铜|铺铜|pour/i};
    try {
      for (const group of groups.slice(0,100)) {
        const text=JSON.stringify(group).slice(0,500000);
        for (const [label,pattern] of Object.entries(rules))
          if (pattern.test(text)) hints[label]=(hints[label]||0)+1;
      }
    } catch (_) {return null;}
    return hints;
  }
  const args = __CLI__.args;
  let identity = 'WRONG_DOCUMENT';
  const focus = async () => {
    const d = await eda.dmt_SelectControl.getCurrentDocumentInfo();
    const p = await eda.dmt_Project.getCurrentProjectInfo();
    if (!p || !p.uuid) { identity='NO_PROJECT'; return null; }
    const name = p.friendlyName || p.name;
    if (name !== 'CP99_R4_BUS6' || args.name !== 'CP99_R4_BUS6') {
      identity = name === 'CP98_BUS6' ? 'ORIGINAL_ACTIVE' : 'WRONG_PROJECT';
      return null;
    }
    if (!d || d.documentType !== 3) { identity='PCB_TAB_REQUIRED'; return null; }
    if (d.uuid !== '5f37feba27a2288f' || args.uid !== d.uuid) {
      identity='COPY_UUID_MISMATCH'; return null;
    }
    if (!d.tabId || d.parentProjectUuid !== p.uuid) {
      identity='PARENT_OR_TAB_MISMATCH'; return null;
    }
    return JSON.stringify([p.uuid, d.uuid, d.tabId]);
  };
  const first = await focus();
  if (!first) return {state:identity};
  if (args.key && args.key !== first) return {state:'FOCUS_CHANGED'};
  const stable = async () => {
    step = 'FOCUS';
    if (await focus() !== first) throw Error();
  };
  const sample = async () => {
    step = 'PARTS';
    const parts = [], pads = [];
    const comps = await eda.pcb_PrimitiveComponent.getAll();
    if (!Array.isArray(comps)) throw Error();
    for (const c of comps) {
      step = 'PARTS';
      const r = c.getState_Designator(), id = c.getState_PrimitiveId();
      if (!id) throw Error();
      parts.push([r, c.getState_Layer(), c.getState_X(), c.getState_Y(), c.getState_Rotation()]);
      step = 'PADS';
      const pins = typeof c.getAllPins === 'function' ? await c.getAllPins() :
        await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(id);
      if (!Array.isArray(pins) || !pins.length) throw Error();
      for (const p of pins) {
        if (p.getState_ParentComponentPrimitiveId() !== id) return null;
        pads.push([r,p.getState_PadNumber(),p.getState_Net()]);
      }
    }
    step = 'NETS';
    const nets = await eda.pcb_Net.getAllNetsName();
    step = 'LINES';
    const tracks = (await eda.pcb_PrimitiveLine.getAll()).map(l=>[
      l.getState_Net(),l.getState_Layer(),l.getState_StartX(),l.getState_StartY(),
      l.getState_EndX(),l.getState_EndY(),l.getState_LineWidth()]);
    step = 'VIAS';
    const vias = (await eda.pcb_PrimitiveVia.getAll()).map(v=>[
      v.getState_Net(),v.getState_X(),v.getState_Y(),v.getState_HoleDiameter(),v.getState_Diameter()]);
    await stable();
    return {parts,pads,nets,tracks,vias};
  };
  const before = await sample();
  if (!before) return {state:'PAD_OWNER'};
  const out = {state:'READ',before,key:first,source:await viaSource(first)};
  await stable();
  out.copper = await copper();
  await stable();
  if (args.drc === true) {
    try {
    step = 'DRC';
    const passed = await eda.pcb_Drc.check(true,false,false);
    await stable();
    step = 'DETAILS';
    const groups = await eda.pcb_Drc.check(true,false,true);
    await stable();
    if (typeof passed !== 'boolean' || !Array.isArray(groups)) {out.drcError='DRC_SHAPE'; return out;}
    out.drc = {passed,groups:groups.length,hints:signals(groups)};
    } catch (_) {
      if (step === 'FOCUS') throw Error();
      out.drcError = step;
      await stable();
      return out;
    }
    out.after = await sample();
    out.sourceAfter = await viaSource(first);
    out.copperAfter = await copper();
    if (!out.after) return {state:'PAD_OWNER'};
  }
  await stable();
  return out;
} catch (_) {
  return {state:step === 'FOCUS' ? 'FOCUS_CHANGED' : 'API_ERROR',step};
}
