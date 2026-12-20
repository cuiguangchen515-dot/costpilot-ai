// project_manager: 在已打开的工程中创建独立原理图页（由 Python 模板渲染，勿手改）
const WANT = '__NEW_SCHEMATIC_NAME__';
const out = { attempts: [], projectId: null, schematic: null, page: null, persistWait: null, ok: false };
function errText(e) { return String(e && e.stack ? e.stack : e); }
function pickSchematic(info) {
  if (!info) return null;
  return { uuid: info.uuid, name: info.name, pages: (info.page || []).map(p => ({ uuid: p.uuid, name: p.name })) };
}
async function waitReady(ms) {
  const t0 = Date.now();
  let s = await eda.dmt_Project.getReadyState().catch(() => 'error');
  while (s !== 'ready' && Date.now() - t0 < ms) {
    await new Promise(r => setTimeout(r, 500));
    s = await eda.dmt_Project.getReadyState().catch(() => 'error');
  }
  return { state: s, elapsedMs: Date.now() - t0 };
}
try {
  out.ready = await waitReady(90000);
  const t0 = Date.now();
  let schematics = [];
  while (Date.now() - t0 < 90000) {
    await eda.dmt_Project.waitForReady().catch(() => false);
    schematics = (await eda.dmt_Schematic.getAllSchematicsInfo().catch(() => []) || []);
    out.attempts.push({ atMs: Date.now() - t0, count: schematics.length });
    if (schematics.length > 0 && schematics.some(s => (s.page || []).length > 0)) break;
    await new Promise(r => setTimeout(r, 1000));
  }
  out.treeBefore = schematics.map(pickSchematic);
  const cur = await eda.dmt_Project.getCurrentProjectInfo();
  out.projectId = cur && cur.uuid;
  if (!out.projectId) throw new Error('project not ready after open');

  const schematicUuid = await eda.dmt_Schematic.createSchematic();
  if (!schematicUuid) throw new Error('createSchematic returned undefined');
  out.readyAfterSchematic = await waitReady(30000);
  await new Promise(r => setTimeout(r, 1500));
  const info = await eda.dmt_Schematic.getSchematicInfo(schematicUuid);
  out.schematic = pickSchematic(info);
  const page = info && (info.page || [])[0];
  out.page = page ? { uuid: page.uuid, name: page.name } : null;
  out.treeAfter = (await eda.dmt_Schematic.getAllSchematicsInfo() || []).map(pickSchematic);
  out.persistWait = await eda.sch_SourceDocument.waitForPersistReady({ projectId: out.projectId })
    .catch(e => ({ error: errText(e) }));
  out.ok = !!(out.schematic && out.page && out.page.uuid);
  if (WANT && out.schematic && out.schematic.name !== WANT) {
    out.nameNote = 'createSchematic chose a different name than requested: ' + out.schematic.name;
  }
} catch (e) {
  out.error = errText(e);
  out.ok = false;
}
return out;
