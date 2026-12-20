// netlist_validator: 只读读取 EDA 实际网表与 WIRE 组（由 Python 模板渲染，勿手改）
const WANT_SCHEMATIC = '__SCHEMATIC_NAME__';
const out = {
  mode: 'read_only', api: {}, structure: [], resolved: {}, wires: [], jlc: null, protel: null, ok: false
};
function errText(e) { return String(e && e.stack ? e.stack : e); }
function wireSnapshot(w) {
  try {
    return {
      id: w.getState_PrimitiveId(),
      type: w.getState_PrimitiveType ? w.getState_PrimitiveType() : null,
      net: w.getState_Net(),
      line: w.getState_Line()
    };
  } catch (e) { return { error: String(e && e.message ? e.message : e) }; }
}
async function waitReady(ms) {
  const t0 = Date.now();
  let s = await eda.dmt_Project.getReadyState().catch(() => 'error');
  while (s !== 'ready' && Date.now() - t0 < ms) {
    await new Promise(r => setTimeout(r, 500));
    s = await eda.dmt_Project.getReadyState().catch(() => 'error');
  }
  return s;
}
try {
  out.readyState = await waitReady(90000);
  const t0 = Date.now();
  let schematics = [];
  while (Date.now() - t0 < 90000) {
    schematics = (await eda.dmt_Schematic.getAllSchematicsInfo().catch(() => []) || []);
    if (schematics.length > 0 && schematics.some(x => (x.page || []).length > 0)) break;
    await new Promise(r => setTimeout(r, 1000));
  }
  out.structure = schematics.map(x => ({
    uuid: x.uuid, name: x.name, pages: (x.page || []).map(p => ({ uuid: p.uuid, name: p.name }))
  }));
  const withPages = schematics.filter(x => (x.page || []).length > 0);
  const target = withPages.find(x => x.name === WANT_SCHEMATIC) || withPages[withPages.length - 1];
  const page = target && (target.page || [])[0];
  if (!page) throw new Error('no schematic page found for netlist read');
  out.resolved = {
    schematic: { uuid: target.uuid, name: target.name },
    page: { uuid: page.uuid, name: page.name }
  };
  await eda.dmt_EditorControl.openDocument(page.uuid);
  out.docReady = await eda.dmt_EditorControl.waitForDocumentReady(page.uuid, 30000).catch(() => false);
  await new Promise(r => setTimeout(r, 3000));

  out.api.hasSchNetlist = !!eda.sch_Netlist;
  out.api.hasSourceNetlist = !!eda.sch_SourceNetlist;
  out.wires = (await eda.sch_PrimitiveWire.getAll() || []).map(wireSnapshot);

  try {
    const jlc = await eda.sch_Netlist.getNetlist('JLCEDA');
    out.jlc = { type: typeof jlc, length: typeof jlc === 'string' ? jlc.length : null, raw: jlc };
  } catch (e) { out.jlc = { error: errText(e) }; }
  try {
    const protel = await eda.sch_Netlist.getNetlist('Protel2');
    out.protel = { type: typeof protel, length: typeof protel === 'string' ? protel.length : null, raw: protel };
  } catch (e) { out.protel = { error: errText(e) }; }

  out.ok = !!(out.jlc && out.jlc.raw) || !!(out.protel && out.protel.raw);
} catch (e) {
  out.error = errText(e);
  out.ok = false;
}
return out;
