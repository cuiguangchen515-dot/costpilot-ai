// Executed only by lceda-pro invoke in one existing visible session.
let step = 'DOCUMENT';
try {
  const focus = async () => {
    const doc = await eda.dmt_SelectControl.getCurrentDocumentInfo();
    if (!doc || doc.documentType !== 3) return {state:'NOT_PCB'};
    const p = await eda.dmt_Project.getCurrentProjectInfo();
    if (!p || !p.uuid || !doc.uuid || !doc.tabId || doc.parentProjectUuid !== p.uuid)
      return {state:'UNCONFIRMED_DOCUMENT'};
    const label = p.friendlyName || p.name;
    if (label !== 'CP98_BUS6') return {state:'WRONG_PROJECT'};
    return {key:JSON.stringify([p.uuid,doc.uuid,doc.tabId])};
  };
  const first = await focus();
  if (!first.key) return first;
  step = 'COMPONENTS';
  const refs = (await eda.pcb_PrimitiveComponent.getAll()).map(x=>x.getState_Designator());
  step = 'NETS';
  const nets = await eda.pcb_Net.getAllNetsName();
  step = 'LINES';
  const lines = await eda.pcb_PrimitiveLine.getAll();
  step = 'VIAS';
  const vias = await eda.pcb_PrimitiveVia.getAll();
  step = 'RECHECK';
  if ((await focus()).key !== first.key) return {state:'FOCUS_CHANGED'};
  if (![nets,lines,vias].every(Array.isArray)) return {state:'SHAPE'};
  return {state:'READ',refs,nets,tracks:lines.length,vias:vias.length};
} catch (_) {
  return {state:'API_ERROR',step};
}
