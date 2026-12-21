// Return only whether the original tab is visible and the number of open 2D PCBs.
try {
  const [project,uid,tab]=JSON.parse(__CLI__.args.key);
  const same=async()=>{
    const p=await eda.dmt_Project.getCurrentProjectInfo();
    return p && p.uuid===project && (p.friendlyName||p.name)==='CP99_R4_BUS6' &&
      uid==='5f37feba27a2288f';
  };
  if (!await same()) return {state:'PROJECT_CHANGED'};
  const tree=await eda.dmt_EditorControl.getSplitScreenTree();
  const ids=new Set();
  let pcbs=0;
  function visit(node) {
    if (!node || typeof node!=='object' || (!Array.isArray(node.tabs) && !Array.isArray(node.children))) throw Error();
    for(const item of node.tabs || []) {
      if (!item.tabId || ids.has(item.tabId) || !Number.isInteger(item.documentType)) throw Error();
      ids.add(item.tabId);
      if (item.documentType===3) pcbs++;
    }
    for(const child of node.children || []) visit(child);
  }
  visit(tree);
  if (!await same()) return {state:'PROJECT_CHANGED'};
  return {state:'TABS',present:ids.has(tab),pcbs,total:ids.size};
} catch (_) {return {state:'TAB_API_UNAVAILABLE'};}