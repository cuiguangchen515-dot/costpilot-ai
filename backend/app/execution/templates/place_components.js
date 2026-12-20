// component_placer: 按真实库名称/device UUID 放置器件并回读实际引脚（由 Python 模板渲染，勿手改）
const LIBRARY_UUID = '__LIBRARY_UUID__';
const SPECS = __SPECS_JSON__;
const ID = { projectId: '__PROJECT_ID__', schematicName: '__SCHEMATIC_NAME__', pageName: '__PAGE_NAME__' };
const out = { id: ID, libraryUuid: LIBRARY_UUID, components: [], persistWait: null, save: null, ok: false };
function errText(e) { return String(e && e.stack ? e.stack : e); }
function unwrap(r) { return r && typeof r === 'object' && 'ok' in r ? (r.ok ? r.value : { __error: r.error }) : r; }
function pinsOf(g) {
  return ((g && g.pins) || []).map(p => ({
    pinId: p.pinId, pinNumber: String(p.pinNumber), pinName: p.pinName, x: p.x, y: p.y
  })).sort((a, b) => Number(a.pinNumber) - Number(b.pinNumber));
}
async function readComponent(primitiveId) {
  let last = null;
  for (let i = 0; i < 6; i++) {
    await new Promise(r => setTimeout(r, 900));
    const g = unwrap(await eda.sch_SourcePrimitiveComponent.get({
      projectId: ID.projectId, schematicName: ID.schematicName, pageName: ID.pageName, primitiveId
    }));
    last = g;
    if (g && !g.__error && (g.pins || []).length > 0) return g;
  }
  return last;
}
try {
  for (const spec of SPECS) {
    const rec = {
      refdes: spec.refdes, primitiveId: null, add: null, detail: null, pins: [],
      pinGeometry: null, pinGeometryError: null, libraryDevice: null, libraryDeviceError: null,
      verification: {}, error: null
    };
    try {
      const add = await eda.sch_SourcePrimitiveComponent.add({
        projectId: ID.projectId, schematicName: ID.schematicName, pageName: ID.pageName,
        libraryUuid: spec.library_uuid, name: spec.library_name, x: spec.x, y: spec.y,
        designator: spec.refdes, rotation: spec.rotation, mirror: spec.mirror,
        properties: { Value: spec.value }
      });
      rec.add = add;
      const added = unwrap(add);
      rec.primitiveId = (added && added.primitiveId) || null;
      if (!rec.primitiveId) rec.error = 'add returned no primitiveId: ' + JSON.stringify(added || null);
      if (rec.primitiveId) {
        const g = await readComponent(rec.primitiveId);
        rec.detail = g && !g.__error ? {
          primitiveId: g.primitiveId, designator: g.designator, x: g.x, y: g.y,
          rotation: g.rotation, mirror: g.mirror, subPartName: g.subPartName, properties: g.properties
        } : null;
        rec.pins = pinsOf(g);
        try {
          rec.pinGeometry = unwrap(await eda.sch_SourcePin.getGeometry({
            projectId: ID.projectId, schematicName: ID.schematicName, pageName: ID.pageName,
            primitiveId: rec.primitiveId
          }));
        } catch (e) { rec.pinGeometryError = errText(e); }
      }
      try {
        const dev = unwrap(await eda.lib_Device.get(spec.device_uuid, spec.library_uuid));
        rec.libraryDevice = dev && !dev.__error ? { uuid: dev.uuid, name: dev.name, association: dev.association } : null;
      } catch (e) { rec.libraryDeviceError = errText(e); }
    } catch (e) {
      rec.error = errText(e);
    }
    const props = (rec.detail && rec.detail.properties) || {};
    const assoc = (rec.libraryDevice && rec.libraryDevice.association) || {};
    const sym = assoc.symbol && (assoc.symbol.uuid || assoc.symbol);
    const fp = assoc.footprint && (assoc.footprint.uuid || assoc.footprint);
    rec.verification = {
      designator: rec.detail && rec.detail.designator,
      value: props.Value,
      supplierPart: props['Supplier Part'],
      supplierPartMatches: props['Supplier Part'] === spec.supplier_part,
      position: rec.detail ? { x: rec.detail.x, y: rec.detail.y, rotation: rec.detail.rotation, mirror: rec.detail.mirror } : null,
      pinCount: rec.pins.length,
      pinNumbers: rec.pins.map(x => x.pinNumber),
      libraryDeviceUuid: rec.libraryDevice && rec.libraryDevice.uuid,
      libraryDeviceName: rec.libraryDevice && rec.libraryDevice.name,
      libraryDeviceMatches: !!rec.libraryDevice && rec.libraryDevice.uuid === spec.device_uuid,
      symbolUuid: sym || null,
      symbolMatches: sym === spec.symbol_uuid,
      footprintUuid: fp || null,
      footprintMatches: fp === spec.footprint_uuid,
      projectSymbolProperty: props.Symbol || null,
      projectFootprintProperty: props.Footprint || null
    };
    out.components.push(rec);
  }
  out.persistWait = await eda.sch_SourceDocument.waitForPersistReady({ projectId: ID.projectId })
    .catch(e => ({ error: errText(e) }));
  try { out.save = await eda.sch_Document.save(); } catch (e) { out.saveError = errText(e); }
  out.ok = out.components.length === SPECS.length && out.components.every(c =>
    c.primitiveId && c.detail && c.pins.length > 0 && !c.error && !c.add.__error
  );
} catch (e) {
  out.error = errText(e);
  out.ok = false;
}
return out;
