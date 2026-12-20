// schematic_router: 按 WirePlan 创建真实导线并回读 WIRE 组（由 Python 模板渲染，勿手改）
const PLAN = __PLAN_JSON__;
const WANT_SCHEMATIC = '__SCHEMATIC_NAME__';
const out = { mode: 'real_write', resolved: {}, plan: PLAN, created: [], beforeWires: [], afterWires: [], save: null, ok: false };
function errText(e) { return String(e && e.stack ? e.stack : e); }
function unwrap(r) { return r && typeof r === 'object' && 'ok' in r ? (r.ok ? r.value : { __error: r.error }) : r; }
function wireSnapshot(w) {
  try {
    return {
      id: w.getState_PrimitiveId(),
      type: w.getState_PrimitiveType ? w.getState_PrimitiveType() : null,
      net: w.getState_Net(),
      line: w.getState_Line(),
      width: w.getState_LineWidth(),
      color: w.getState_Color(),
      lineType: w.getState_LineType()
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
  const withPages = schematics.filter(x => (x.page || []).length > 0);
  const target = withPages.find(x => x.name === WANT_SCHEMATIC) || withPages[withPages.length - 1];
  const page = target && (target.page || [])[0];
  if (!page) throw new Error('schematic page not found for wire creation');
  out.resolved = {
    schematic: { uuid: target.uuid, name: target.name },
    page: { uuid: page.uuid, name: page.name }
  };
  await eda.dmt_EditorControl.openDocument(page.uuid);
  out.docReady = await eda.dmt_EditorControl.waitForDocumentReady(page.uuid, 30000).catch(() => false);
  await new Promise(r => setTimeout(r, 3000));
  try { out.consistent = await eda.sch_Document.waitForAllDocsConsistent(); } catch (e) { out.consistentError = errText(e); }
  out.beforeWires = (await eda.sch_PrimitiveWire.getAll() || []).map(wireSnapshot);

  for (const item of PLAN) {
    for (const path of item.paths) {
      const flat = path.flat();
      const rec = { net: item.net, path: flat, points: path };
      try {
        const w = await eda.sch_PrimitiveWire.create(flat, item.net);
        rec.result = w ? wireSnapshot(w) : null;
        rec.apiOk = !!w;
        if (!w) rec.error = 'sch_PrimitiveWire.create returned empty';
      } catch (e) {
        rec.apiOk = false;
        rec.error = errText(e);
      }
      out.created.push(rec);
      await new Promise(r => setTimeout(r, 350));
    }
  }
  await new Promise(r => setTimeout(r, 1500));
  out.afterWires = (await eda.sch_PrimitiveWire.getAll() || []).map(wireSnapshot);
  out.persistWait = await eda.sch_SourceDocument.waitForPersistReady({ projectId: '__PROJECT_ID__' })
    .catch(e => ({ error: errText(e) }));
  try { out.save = await eda.sch_Document.save(); } catch (e) { out.saveError = errText(e); }
  out.ok = out.created.length > 0 && out.created.every(x => x.apiOk) && out.afterWires.length > 0;
} catch (e) {
  out.error = errText(e);
  out.ok = false;
}
return out;
