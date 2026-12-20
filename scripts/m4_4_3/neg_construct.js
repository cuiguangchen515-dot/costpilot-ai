// M4.4.3 负向测试：在工程副本中构造异常并读取真实网表。
const WANT_SCHEMATIC = '__SCHEMATIC__';
const MODE = '__MODE__';
const CASE_ID = '__CASE_ID__';
const TARGET_NET = '__TARGET_NET__';
const BRIDGE_PATH = __BRIDGE_PATH__;
const BRIDGE_FLAT = Array.isArray(BRIDGE_PATH[0]) ? BRIDGE_PATH.flat() : BRIDGE_PATH;
const out = {
  phase: 'm443_' + CASE_ID, caseId: CASE_ID, mode: MODE,
  operation: null, structure: [], resolved: {},
  beforeWires: [], afterWires: [], jlc: null, protel: null, ok: false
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
  out.readyState = await waitReady(60000);
  const t0 = Date.now();
  let schematics = [];
  while (Date.now() - t0 < 60000) {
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
  if (!page) throw new Error('no schematic page found in copy');
  out.resolved = {
    schematic: { uuid: target.uuid, name: target.name },
    page: { uuid: page.uuid, name: page.name }
  };
  await eda.dmt_EditorControl.openDocument(page.uuid);
  out.docReady = await eda.dmt_EditorControl.waitForDocumentReady(page.uuid, 30000).catch(() => false);
  await new Promise(r => setTimeout(r, 3000));

  out.beforeWires = (await eda.sch_PrimitiveWire.getAll() || []).map(wireSnapshot);
  const op = { mode: MODE, ok: false };
  if (MODE === 'bridge') {
    const w = await eda.sch_PrimitiveWire.create(BRIDGE_FLAT, 'NEG_' + CASE_ID);
    op.created = w ? wireSnapshot(w) : null;
    op.ok = !!w;
  } else if (MODE === 'delete_wire') {
    const targets = out.beforeWires.filter(w => w.net === TARGET_NET);
    if (targets.length < 1) throw new Error('target net not found: ' + TARGET_NET);
    op.target = targets[0];
    op.deleted = await eda.sch_PrimitiveWire.delete(targets[0].id);
    op.ok = !!op.deleted;
  } else if (MODE === 'delete_all_net') {
    const targets = out.beforeWires.filter(w => w.net === TARGET_NET);
    if (targets.length < 1) throw new Error('target net not found: ' + TARGET_NET);
    op.targets = targets;
    op.deleted = [];
    for (const t of targets) {
      const ok = await eda.sch_PrimitiveWire.delete(t.id);
      op.deleted.push({ id: t.id, ok: !!ok });
      op.ok = op.ok || !!ok;
    }
  } else {
    throw new Error('unknown mode: ' + MODE);
  }
  out.operation = op;

  await new Promise(r => setTimeout(r, 2000));
  out.save = await eda.sch_Document.save().catch(e => ({ error: errText(e) }));
  out.afterWires = (await eda.sch_PrimitiveWire.getAll() || []).map(wireSnapshot);
  await new Promise(r => setTimeout(r, 1500));

  try { out.jlc = { raw: await eda.sch_Netlist.getNetlist('JLCEDA') }; } catch (e) { out.jlc = { error: errText(e) }; }
  try { out.protel = { raw: await eda.sch_Netlist.getNetlist('Protel2') }; } catch (e) { out.protel = { error: errText(e) }; }
  out.ok = !!op.ok && !!(out.jlc && out.jlc.raw) && !!(out.protel && out.protel.raw);
} catch (e) {
  out.ok = false;
  out.error = errText(e);
}
return out;
