// Read-only review sheet. Reuse the production board and price components.
const fs = require('node:fs'), path = require('node:path');
const root = path.resolve(__dirname,'..');
const folder=process.argv[2]?path.resolve(process.argv[2]):path.join(root,'results/flow99');
const flow = JSON.parse(fs.readFileSync(path.join(folder,'flow.json'),'utf8'));
if(flow.mode!=='OFFLINE_HTTP_MOCK'||flow.editedQuote?.editQuote?.targetHz!==1060) throw Error('Use C2 offline RC flow');
const React = require('react'), {renderToStaticMarkup} = require('react-dom/server');
const out = require('esbuild').buildSync({absWorkingDir:__dirname,write:false,platform:'node',bundle:true,
  format:'cjs',packages:'external',jsx:'automatic',stdin:{resolveDir:__dirname,contents:
    "export {Board} from './src/studio/Board';export {Reprice} from './src/studio/Reprice'"}}).outputFiles[0];
const temp = fs.mkdtempSync(path.join(__dirname,'review-'));
const modulePath=path.join(temp,'components.cjs');
fs.writeFileSync(modulePath,out.contents);
const {Board,Reprice} = require(modulePath);
fs.unlinkSync(modulePath);
fs.rmdirSync(temp);
const h=React.createElement;
const main=renderToStaticMarkup(h('div',{className:'cp'},
  h('main',{className:'sheet'},
    h('header',null,h('b',null,'CostPilot AI   /   S9.9 C2'),h('span',null,'离线流程复核 · release=false')),
    h('div',{className:'split'},
      h('section',null,h('div',{className:'tag'},'RC 低通滤波器   /   27 × 16 mm'),
        h('h1',null,flow.command),
        h('p',null,flow.request),
        h(Board,{geometry:flow.geometry,width:27,height:16,staticView:true}),
        h('h2',null,'修改影响'),
        h('p',null,'原理图与 PCB 均已读回。R1 从 C859094 换成 C23231，涉及 IN 和 OUT。走线与过孔保持原有几何。'),
        h('p',null,'目标频率为 1.06 kHz，改值后约为 156 Hz，已偏离目标。撤销后工程字节与初始工程一致。'),
        h('small',null,'静态复核页 · 使用实际工程回读坐标，仅显示走线、过孔和位号。嘉立创原生 DRC 待测。')),
      h('aside',null,h('h2',null,'物料与性能变化'),h(Reprice,{value:flow.editedQuote}))))));
const css=fs.readFileSync(path.join(root,'web/studio.css'),'utf8');
const page='<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CostPilot · RC 改件复核</title><style>'+css+`
.cp .sheet{max-width:1000px;padding:22px;margin:auto}.sheet header,.split{display:flex;gap:24px;justify-content:space-between}
.sheet header{color:#136c54;margin-bottom:18px}.split>section,.split>aside{padding:24px;border-radius:14px;background:white;border:1px solid #d7e4df}
.split>section{flex:1;min-width:0}.split>aside{width:370px}.sheet .tag,.sheet small{color:#4b7368}.sheet h1{font-size:27px;margin:8px 0}.sheet h2{font-size:17px;margin:0}
.sheet .cp-board{margin:20px 0}.sheet .cp-board select{pointer-events:none}.sheet .cp-diagram{max-height:300px}.sheet .cp-reprice small{font-size:12px}
@media(max-width:760px){.split{display:block}.split>aside{margin-top:12px;width:auto}.cp .sheet{padding:12px}.split>section,.split>aside{padding:16px}}
</style></head><body>`+main+'</body></html>';
fs.writeFileSync(path.join(folder,'CostPilot_RC_C2.html'),page);