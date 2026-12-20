// component_placer: 通过 device UUID 从真实库读取器件绑定（由 Python 模板渲染，勿手改）
const DEVICE_UUID = '__DEVICE_UUID__';
const LIBRARY_UUID = '__LIBRARY_UUID__';
const out = { deviceUuid: DEVICE_UUID, libraryUuid: LIBRARY_UUID, device: null, association: null, ok: false };
function errText(e) { return String(e && e.stack ? e.stack : e); }
function unwrap(r) { return r && typeof r === 'object' && 'ok' in r ? (r.ok ? r.value : { __error: r.error }) : r; }
try {
  const dev = unwrap(await eda.lib_Device.get(DEVICE_UUID, LIBRARY_UUID));
  if (!dev || dev.__error) throw new Error('lib_Device.get failed: ' + JSON.stringify(dev || null));
  const assoc = dev.association || {};
  out.device = { uuid: dev.uuid || null, name: dev.name || null };
  out.association = {
    symbol: assoc.symbol && (assoc.symbol.uuid || assoc.symbol) || null,
    footprint: assoc.footprint && (assoc.footprint.uuid || assoc.footprint) || null
  };
  out.ok = !!(dev.uuid && out.association.symbol && out.association.footprint);
  if (!out.ok) out.error = 'library device lacks uuid/symbol/footprint association';
} catch (e) {
  out.error = errText(e);
  out.ok = false;
}
return out;
