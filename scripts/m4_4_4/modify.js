// M4.4.4 局部修改：替换器件 / 局部重布 / 单引脚改网（由 Python 渲染）。
const WANT_SCHEMATIC = '__SCHEMATIC__';
const MODE = '__MODE__';
const PARAMS = __PARAMS_JSON__;
const out = { mode: MODE, params: PARAMS, ok: false, before: null, after: null, operation: null };
function errText(e) { return String(e && e.stack ? e.stack : e); }
function readState(obj, keys) {
  const o = {};
  for (const k of keys) {
    const fn = obj['getState_' + k];
    if (typeof fn === 'function') {
      try { o[k.charAt(0).toLowerCase() + k.slice(1)] = fn.call(obj); } catch (e) { o[k] = 'ERR:' + e.message; }
    }
  }
  return o;
}
async function snapshot() {
  const comps = await eda.sch_PrimitiveComponent.getAll();
  const items = [];
  for (const c of (comps || [])) {
    const item = readState(c, ['PrimitiveId','ComponentType','Component','X','Y','Rotation','Mirror','Designator','Name','Symbol','Footprint','OtherProperty']);
    try {
      const pins = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(item.primitiveId);
      item.pins = (pins || []).map(p => {
        const o = {};
        for (const k of Object.getOwnPropertyNames(p)) {
          if (k.startsWith('getState_')) {
            const short = k.slice(9);
            try { o[short.charAt(0).toLowerCase() + short.slice(1)] = p[k](); } catch (e) { o[short] = 'ERR'; }
          }
        }
        const src = Object.keys(o).length ? o : (p || {});
        const number = src.pinNumber != null ? src.pinNumber : (src.number != null ? src.number : (src.pin != null ? src.pin : src.PinNumber));
        return {
          pinNumber: String(number),
          pinName: src.pinName || src.name || '',
          x: Number(src.x != null ? src.x : src.X),
          y: Number(src.y != null ? src.y : src.Y)
        };
      });
    } catch (e) { item.pinsError = errText(e); }
    items.push(item);
  }
  const wires = (await eda.sch_PrimitiveWire.getAll() || []).map(w =>
    readState(w, ['PrimitiveId','Net','Line','LineWidth','LineType']));
  return { components: items, wires };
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
  let schematics = [];
  const t0 = Date.now();
  while (Date.now() - t0 < 60000) {
    schematics = (await eda.dmt_Schematic.getAllSchematicsInfo().catch(() => []) || []);
    if (schematics.some(x => (x.page || []).length > 0)) break;
    await new Promise(r => setTimeout(r, 1000));
  }
  const withPages = schematics.filter(x => (x.page || []).length > 0);
  const target = withPages.find(x => x.name === WANT_SCHEMATIC) || withPages[withPages.length - 1];
  const page = target && (target.page || [])[0];
  if (!page) throw new Error('no schematic page');
  out.projectInfo = await eda.dmt_Project.getCurrentProjectInfo();
  out.target = { schematicName: target.name, pageName: page.name };
  await eda.dmt_EditorControl.openDocument(page.uuid);
  out.docReady = await eda.dmt_EditorControl.waitForDocumentReady(page.uuid, 30000).catch(() => false);
  await new Promise(r => setTimeout(r, 2500));
  out.before = await snapshot();

  if (MODE === 'snapshot') {
    out.ok = true;
  } else if (MODE === 'replace') {
    const old = out.before.components.find(c => c.designator === PARAMS.refdes);
    if (!old) throw new Error('component not found: ' + PARAMS.refdes);
    const deleted = await eda.sch_PrimitiveComponent.delete(old.primitiveId);
    if (!deleted) throw new Error('delete failed: ' + PARAMS.refdes);
    const add = await eda.sch_SourcePrimitiveComponent.add({
      projectId: out.projectInfo.uuid, schematicName: out.target.schematicName, pageName: out.target.pageName,
      libraryUuid: PARAMS.libraryUuid, name: PARAMS.deviceName,
      x: old.x, y: old.y, designator: PARAMS.refdes,
      rotation: old.rotation, mirror: old.mirror,
      properties: { Value: PARAMS.value }
    });
    out.operation = { oldPrimitiveId: old.primitiveId, add };
    if (add && add.__error) throw new Error('add failed: ' + JSON.stringify(add.__error));
  } else if (MODE === 'rewire') {
    const nets = new Set(PARAMS.nets);
    const removed = [];
    for (const w of out.before.wires) {
      if (nets.has(w.net)) {
        const ok = await eda.sch_PrimitiveWire.delete(w.primitiveId);
        removed.push({ id: w.primitiveId, net: w.net, ok: !!ok });
      }
    }
    const created = [];
    for (const route of PARAMS.routes) {
      for (const path of route.paths) {
        const flat = Array.isArray(path[0]) ? path.flat() : path;
        const w = await eda.sch_PrimitiveWire.create(flat, route.net);
        created.push({ net: route.net, id: w ? w.getState_PrimitiveId() : null, ok: !!w });
      }
    }
    out.operation = { removed, created };
  } else if (MODE === 'move_net') {
    const removed = [];
    for (const w of out.before.wires) {
      if (w.net === PARAMS.fromNet) {
        const ok = await eda.sch_PrimitiveWire.delete(w.primitiveId);
        removed.push({ id: w.primitiveId, net: w.net, ok: !!ok });
      }
    }
    const created = [];
    for (const item of [{ net: PARAMS.fromNet, path: PARAMS.stubPath }, { net: PARAMS.toNet, path: PARAMS.connectorPath }]) {
      const flat = Array.isArray(item.path[0]) ? item.path.flat() : item.path;
      const w = await eda.sch_PrimitiveWire.create(flat, item.net);
      created.push({ net: item.net, id: w ? w.getState_PrimitiveId() : null, ok: !!w });
    }
    out.operation = { removed, created };
  } else {
    throw new Error('unknown mode: ' + MODE);
  }

  await new Promise(r => setTimeout(r, 1500));
  out.save = await eda.sch_Document.save().catch(e => ({ error: errText(e) }));
  await new Promise(r => setTimeout(r, 1500));
  out.after = await snapshot();
  out.ok = !!out.save && !out.save.error;
} catch (e) {
  out.ok = false;
  out.error = errText(e);
}
return out;
