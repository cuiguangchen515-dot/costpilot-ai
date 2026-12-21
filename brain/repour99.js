// Only this action may change the disposable copy. Never saves or opens a document.
const args = __CLI__.args;
const focus = async () => {
  const d = await eda.dmt_SelectControl.getCurrentDocumentInfo();
  const p = await eda.dmt_Project.getCurrentProjectInfo();
  return !!(d && p && p.uuid && d.documentType === 3 && d.tabId &&
    d.uuid === '5f37feba27a2288f' && d.parentProjectUuid === p.uuid &&
    (p.friendlyName || p.name) === 'CP99_R4_BUS6' &&
    JSON.stringify([p.uuid,d.uuid,d.tabId]) === args.key);
};
let started=false;
try {
  if (!await focus()) return {state:'WRONG_DOCUMENT'};
  const pours=await eda.pcb_PrimitivePour.getAll();
  const spec=pours.map(p=>[p.getState_Layer(),p.getState_Net()]).sort((a,b)=>a[0]-b[0]);
  if (JSON.stringify(spec)!=='[[1,"GND"],[2,"GND"],[15,"GND"],[17,"VCC"],[18,"GND"]]')
    return {state:'WRONG_POURS'};
  if (typeof eda.pcb_PrimitivePour.rebuildAllCopperRegions!=='function')
    return {state:'UNSUPPORTED'};
  if (!await focus()) return {state:'FOCUS_CHANGED'};
  started=true;
  const fills=await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
  if (!await focus()) return {state:'FOCUS_CHANGED_AFTER'};
  return {state:'RETURNED',count:Array.isArray(fills)?fills.length:null};
} catch (_) { return {state:started?'UNCERTAIN':'PRECHECK_ERROR'}; }
