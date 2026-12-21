// Runs the exact fixed CLI payload against an isolated API double, without EDA.
const fs = require('node:fs');
const path = require('node:path');
const {sample,mode,source,r2args,r4} = JSON.parse(fs.readFileSync(0,'utf8'));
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
    uuid:r4?r4.uid:'pcb',tabId:(++calls>1 && mode==='focus')?'changed':'tab',parentProjectUuid:'p',documentType:3})},
  dmt_Project:{getCurrentProjectInfo:async()=>({uuid:'p',name:mode==='wrong'?'other':(r4?r4.name:'CP98_BUS6')})},
  pcb_PrimitiveComponent:all(comps),
  pcb_PrimitiveLine:all(sample.tracks.map(r=>wrap('Net Layer StartX StartY EndX EndY LineWidth',r))),
  pcb_PrimitiveVia:all(sample.vias.map(r=>wrap('Net X Y HoleDiameter Diameter',r))),
  pcb_Net:{getAllNetsName:async()=>sample.nets},
  pcb_PrimitivePour:{
    getAll:async()=>[[1,'GND'],[2,'GND'],[15,'GND'],[17,mode==='badPour'?'GND':'VCC'],[18,'GND']]
      .map(([l,n])=>wrap('Layer Net PrimitiveId',[l,n,'a'+l])),
    rebuildAllCopperRegions:async()=>{ checks++;return [1,2,3,4,5] }
  },
  pcb_PrimitivePoured:{getAll:async()=>mode==='dirty'?[]:[1,2,15,17,18].map(l=>
    wrap('PourPrimitiveId PourFills',['a'+l,[{}]]))},
  pcb_Drc:{check:async(strict,ui,verbose)=>{
    if (!strict || ui || verbose !== Boolean(checks++)) throw Error();
    if (mode==='throw') throw Error('private');
    if (mode==='shape') return {};
    if(mode==='dirty')return verbose?[{text:'连接性错误 GND VCC 贴片焊盘 过孔',private:'do-not-copy'}]:false;
    return verbose ? (mode==='groups'?[{private:true}]:[]) : mode!=='fail';
  }}
};
const body=fs.readFileSync(path.join(__dirname,r4?(r4.rebuild?'../repour99.js':'../read99r4.js'):r2args?'../bus6r2.js':'../native99.js'),'utf8');
const AsyncFunction=Object.getPrototypeOf(async()=>{}).constructor;
new AsyncFunction('eda','__CLI__',body)(eda,{args:r2args||{name:'CP98_BUS6',uid:'pcb',drc:mode!=='read'}})
  .then(result=>console.log(JSON.stringify({result,checks})));
