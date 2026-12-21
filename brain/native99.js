// Fixed read operation for lceda-pro invoke. No editor writes or project-supplied code.
let step = 'DOCUMENT';
try {
  const args = __CLI__.args;
  const focus = async () => {
    const d = await eda.dmt_SelectControl.getCurrentDocumentInfo();
    const p = await eda.dmt_Project.getCurrentProjectInfo();
    if (!d || d.documentType !== 3 || !p || !p.uuid || !d.uuid || !d.tabId ||
        d.parentProjectUuid !== p.uuid || (p.friendlyName || p.name) !== args.name ||
        (args.uid && args.uid !== d.uuid)) return null;
    return JSON.stringify([p.uuid, d.uuid, d.tabId]);
  };
  const first = await focus();
  if (!first) return {state:'WRONG_DOCUMENT'};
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
  const out = {state:'READ',before};
  if (args.drc === true) {
    step = 'DRC';
    const passed = await eda.pcb_Drc.check(true,false,false);
    await stable();
    step = 'DETAILS';
    const groups = await eda.pcb_Drc.check(true,false,true);
    await stable();
    if (typeof passed !== 'boolean' || !Array.isArray(groups)) return {state:'DRC_SHAPE'};
    out.drc = {passed,groups:groups.length};
    out.after = await sample();
    if (!out.after) return {state:'PAD_OWNER'};
  }
  await stable();
  return out;
} catch (_) {
  return {state:step === 'FOCUS' ? 'FOCUS_CHANGED' : 'API_ERROR',step};
}
