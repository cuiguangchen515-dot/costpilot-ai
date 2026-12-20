// project_manager: 等待持久化并保存当前工程（由 Python 模板渲染，勿手改）
const PROJECT_ID = '__PROJECT_ID__';
const out = { projectId: PROJECT_ID, persistWait: null, save: null, ok: false };
function errText(e) { return String(e && e.stack ? e.stack : e); }
try {
  out.persistWait = await eda.sch_SourceDocument.waitForPersistReady({ projectId: PROJECT_ID })
    .catch(e => ({ error: errText(e) }));
  try {
    out.save = await eda.sch_Document.save();
  } catch (e) {
    out.saveError = errText(e);
  }
  out.ok = !out.saveError && out.save !== false;
} catch (e) {
  out.error = errText(e);
  out.ok = false;
}
return out;
