// persistence_validator: 快照器件 / 引脚 / 导线 / 工程树（由 Python 模板渲染，勿手改）
const DESIGNATORS = __DESIGNATORS_JSON__;
const PRIMITIVE_IDS = __PRIMITIVE_IDS_JSON__;
const WANT_SCHEMATIC = '__SCHEMATIC_NAME__';
const out = { structure: [], projectId: null, resolved: {}, components: [], wires: [], persistState: null, ok: false };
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
  out.structure = schematics.map(x => ({ uuid: x.uuid, name: x.name, pages: (x.page || []).map(p => ({ uuid: p.uuid, name: p.name })) }));
  const cur = await eda.dmt_Project.getCurrentProjectInfo();
  out.projectId = cur && cur.uuid;
  const withPages = schematics.filter(x => (x.page || []).length > 0);
  const target = withPages.find(x => x.name === WANT_SCHEMATIC) || withPages[withPages.length - 1];
  const page = target && (target.page || [])[0];
  if (!page) throw new Error('schematic page not found for snapshot');
  out.resolved = { schematic: { uuid: target.uuid, name: target.name }, page: { uuid: page.uuid, name: page.name } };
  await eda.dmt_EditorControl.openDocument(page.uuid);
  out.docReady = await eda.dmt_EditorControl.waitForDocumentReady(page.uuid, 30000).catch(() => false);
  await new Promise(r => setTimeout(r, 2000));

  for (const refdes of DESIGNATORS) {
    const primitiveId = PRIMITIVE_IDS[refdes] || null;
    let g = null;
    try {
      if (primitiveId) {
        g = unwrap(await eda.sch_SourcePrimitiveComponent.get({
          projectId: out.projectId, schematicName: target.name, pageName: page.name, primitiveId
        }));
      }
      if (!g || g.__error || !(g.pins || []).length) {
        g = unwrap(await eda.sch_SourcePrimitiveComponent.get({
          projectId: out.projectId, schematicName: target.name, pageName: page.name, designator: refdes
        }));
      }
    } catch (e) { g = { __error: errText(e) }; }
    out.components.push({
      refdes,
      primitiveId: primitiveId || null,
      detail: g && !g.__error ? {
        primitiveId: g.primitiveId, designator: g.designator, x: g.x, y: g.y,
        rotation: g.rotation, mirror: g.mirror, subPartName: g.subPartName, properties: g.properties
      } : null,
      pins: ((g && g.pins) || []).map(p => ({
        pinId: p.pinId, pinNumber: String(p.pinNumber), pinName: p.pinName, x: p.x, y: p.y
      })).sort((a, b) => Number(a.pinNumber) - Number(b.pinNumber))
    });
  }
  out.wires = (await eda.sch_PrimitiveWire.getAll() || []).map(wireSnapshot);
  out.persistState = await eda.sch_SourceDocument.getPersistState({ projectId: out.projectId })
    .catch(e => ({ error: errText(e) }));
  out.ok = out.components.length === DESIGNATORS.length &&
    out.components.every(c => c.detail && c.pins.length > 0);
} catch (e) {
  out.error = errText(e);
  out.ok = false;
}
return out;
