// Runs the exact fixed CLI payload against an isolated API double, without EDA.
const fs = require('node:fs');
const path = require('node:path');
const {sample,mode,source,r2args} = JSON.parse(fs.readFileSync(0,'utf8'));
const wrap = (names, row) => Object.fromEntries(names.split(' ').map((k,i)=>['getState_'+k,()=>row[i]]));
const all = items => ({getAll:async()=>items});
const comps = sample.parts.map((r,i)=>{
  const c = wrap('Designator Layer X Y Rotation PrimitiveId',[...r,i+1]);
  c.getAllPins = async()=>sample.pads.filter(p=>p[0]===r[0]).map(p=>
    wrap('ParentComponentPrimitiveId PadNumber Net',[mode==='owner'?0:i+1,p[1],p[2]]));
  return c;
});
let calls=0, checks=0;
const eda = {
  sys_FileManager:{getDocumentSource:async()=>source},
  dmt_SelectControl:{getCurrentDocumentInfo:async()=>({
    uuid:'pcb',tabId:(++calls>1 && mode==='focus')?'changed':'tab',parentProjectUuid:'p',documentType:3})},
  dmt_Project:{getCurrentProjectInfo:async()=>({uuid:'p',name:mode==='wrong'?'other':'CP98_BUS6'})},
  pcb_PrimitiveComponent:all(comps),
  pcb_PrimitiveLine:all(sample.tracks.map(r=>wrap('Net Layer StartX StartY EndX EndY LineWidth',r))),
  pcb_PrimitiveVia:all(sample.vias.map(r=>wrap('Net X Y HoleDiameter Diameter',r))),
  pcb_Net:{getAllNetsName:async()=>sample.nets},
  pcb_Drc:{check:async(strict,ui,verbose)=>{
    if (!strict || ui || verbose !== Boolean(checks++)) throw Error();
    if (mode==='throw') throw Error('private');
    if (mode==='shape') return {};
    return verbose ? (mode==='groups'?[{private:true}]:[]) : mode!=='fail';
  }}
};
const body=fs.readFileSync(path.join(__dirname,r2args?'../bus6r2.js':'../native99.js'),'utf8');
const AsyncFunction=Object.getPrototypeOf(async()=>{}).constructor;
new AsyncFunction('eda','__CLI__',body)(eda,{args:r2args||{name:'CP98_BUS6',uid:'pcb',drc:mode!=='read'}})
  .then(result=>console.log(JSON.stringify({result,checks})));
