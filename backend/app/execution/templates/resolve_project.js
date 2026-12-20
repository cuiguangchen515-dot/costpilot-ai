// project_manager: 重开工程后解析工程树、图页与 projectId（由 Python 模板渲染，勿手改）
const WANT = '__SCHEMATIC_NAME__';
const out = { structure: [], projectId: null, schematic: null, page: null, found: false, ok: false };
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
  return s;
}
try {
  out.readyState = await waitReady(90000);
  const t0 = Date.now();
  let schematics = [];
  while (Date.now() - t0 < 90000) {
    await eda.dmt_Project.waitForReady().catch(() => false);
    schematics = (await eda.dmt_Schematic.getAllSchematicsInfo().catch(() => []) || []);
    if (schematics.length > 0 && schematics.some(s => (s.page || []).length > 0)) break;
    await new Promise(r => setTimeout(r, 1000));
  }
  out.structure = schematics.map(pickSchematic);
  const cur = await eda.dmt_Project.getCurrentProjectInfo();
  out.projectId = cur && cur.uuid;
  const withPages = schematics.filter(s => (s.page || []).length > 0);
  const target = WANT ? withPages.find(s => s.name === WANT) : withPages[withPages.length - 1];
  if (target) {
    out.found = true;
    out.schematic = { uuid: target.uuid, name: target.name };
    const page = (target.page || [])[0];
    out.page = page ? { uuid: page.uuid, name: page.name } : null;
  }
  out.ok = !!(out.projectId && out.structure.length);
} catch (e) {
  out.error = errText(e);
  out.ok = false;
}
return out;
