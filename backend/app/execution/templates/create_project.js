// project_manager: 在裸会话中创建全新 eprj3 工程（由 Python 模板渲染，勿手改）
const NAME = '__PROJECT_NAME__';
const DESCRIPTION = '__DESCRIPTION__';
const out = { name: NAME, projectUuid: null, projectInfo: null, ok: false };
function errText(e) { return String(e && e.stack ? e.stack : e); }
try {
  const uuid = await eda.dmt_Project.createProject(
    NAME, NAME, undefined, undefined, DESCRIPTION, 1, 'eprj3'
  );
  out.projectUuid = uuid || null;
  await new Promise(r => setTimeout(r, 1500));
  if (uuid) {
    out.projectInfo = await eda.dmt_Project.getProjectInfo(uuid).catch(e => ({ error: errText(e) }));
  }
  out.ok = !!uuid;
} catch (e) {
  out.error = errText(e);
  out.ok = false;
}
return out;
