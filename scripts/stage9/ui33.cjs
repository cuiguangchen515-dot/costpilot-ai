// Render the real coordinate readers against locally generated files. No browser or network.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const base=path.resolve(__dirname,'../../frontend')
const esbuild=require(path.join(base,'node_modules/esbuild'))
const res=esbuild.buildSync({stdin:{contents:`
 import {Costs33} from './src/studio/Mixed33'
 import Studio from './src/studio/Studio'
 import {Board} from './src/studio/Board'
 import {Diagram} from './src/studio/Sheet18'
 import {renderToStaticMarkup as render} from 'react-dom/server'
 export function draw(x,q){
   return [render(<Studio/>), render(<Diagram d={x.diagram}/>),render(<Board staticView geometry={x.geometry} width={34} height={x.height}/>),render(<Costs33 q={q}/>)]
 }`,loader:'tsx',resolveDir:base},bundle:true,platform:'node',format:'cjs',jsx:'automatic',loader:{'.css':'empty'},
 define:{'process.env.NODE_ENV':'"production"'},write:false})
const dir=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'cp33-'))
const file=path.join(dir,'render.cjs')
fs.writeFileSync(file,res.outputFiles[0].contents)
const {draw}=require(file)
fs.unlinkSync(file)
fs.rmdirSync(dir)
function read(name){return JSON.parse(fs.readFileSync(path.join(process.argv[2],name+'.json'),'utf8'))}
const dollars=n=>'$'+(n/10000).toFixed(2)
function review(key,title,change){
 const a=read(key+'1'),b=read(key+'2'),q=read(key+'_reference')
 function panel(x,i){
  const [home,sch,pcb,price]=draw(x,q)
  assert(home.includes('混合信号板')&&home.includes('预览变更'))
  for(const {ref} of x.rows)assert(sch.includes('>'+ref+'<')&&pcb.includes('>'+ref+'<'))
  assert(sch.includes('S33')&&!sch.includes('S30 R1'))
  assert(price.includes('INCOMPLETE')&&price.includes('C2286'))
  return `<details ${i===2?'open':''}><summary>V${i}　${x.file}　·　${x.rows.length} 件　/　${x.counts.nets} 网　/　34 × ${x.height} mm</summary>
  <div class="compare"><div>${sch}</div><div>${pcb}</div></div><code>SHA-256　${x.sha256}</code></details>`
 }
 return `<section><h2>${title}</h2><p>${change}</p><div class="total">${dollars(q.previous.pricedSubtotal)} → ${dollars(q.current.pricedSubtotal)}
 <small>${q.referenceDelta===null?'功能已变，不能认定降本':' 同一电路，仅比较已计价部分'}</small></div>
 ${panel(b,2)}${panel(a,1)}<details><summary>查看物料用量与 LCSC 价格来源</summary><div class="scroll">${draw(b,q)[3]}</div></details></section>`
}
const html=`<!doctype html><html lang="zh-CN"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CostPilot AI · S31–S33 混合板评审</title><style>
body{font:16px/1.65 system-ui,"Microsoft YaHei";background:#eff4f1;color:#173a37;max-width:1220px;margin:2% auto;padding:0 2%}
header,section:not(.cp-board){background:white;border-radius:18px;padding:clamp(14px,3vw,34px);margin:16px 0}
header{background:#103e39;color:#fff}header small{color:#95e6bf;letter-spacing:.08em}h1,h2{margin:8px 0;line-height:1.25}
.compare{display:grid;grid-template-columns:1.65fr 1fr;gap:18px;align-items:start}.compare>*{min-width:0}svg{width:100%;height:auto}.cp-rail{display:none}
.total{font-size:24px;font-weight:700;color:#126d54}small{font-weight:400;font-size:14px}td small{display:block}
details{border-top:1px solid #d4e1de;margin-top:14px}summary{cursor:pointer;padding:12px 0;font-weight:600}
table{width:100%;min-width:670px;text-align:left;border-collapse:collapse}th,td{padding:9px 4px;border-bottom:1px solid #dae5de}
code{word-break:break-all;color:#506761;font-size:12px}.scroll{overflow:auto}a{color:#086853}
@media(max-width:760px){.compare{display:block}.total small{display:block}}</style>
<header><small>COSTPILOT AI　 /　 S31 – S33　 /　 2026.12.24</small>
<h1>混合信号板 · 换料与改图</h1><p>展开 V1 对照修改前的原理图、走线与位号。图形取自导出工程，PCB 预览省略焊盘和铜皮。下方价格为 100 套已计价物料参考小计，美元计价。</p>
<small>release=false　 /　 嘉立创原生待验　 /　 本轮 DeepSeek 仅模拟响应</small></header>
${review('trio','01　保留三路功能，只换 10 kΩ 电阻','一级低通、二分压、红灯指示。R11、R21、R23 从国巨 C98220 改为厚声 C25804。板形、走线和标称阻值保持一致。快照相差约三个月，实际价差有待同日凭证核对。')}
${review('quad','02　四路重新分配功能','CH1 从两级低通改成一级，CH2 从红灯改成二分压，CH4 从二分压改为红灯。CH3 保持一级低通。器件从 18 件变为 16 件。')}
<section><h2>验证边界</h2><p>3.3 V 共地，按理想源和高阻负载评估。低通每级 10 kΩ、10 nF，无缓冲两级考虑级间负载。二分压为两只等阻电阻。LED 支路串 270 Ω，TAP 仅表示阳极测点。</p>
<p>接插件料号未绑定，真实核价 INCOMPLETE。快照来源见各例物料表。公开价格不含已核实的税费条件，未纳入 PCB、贴装和物流，不能作为采购依据。实物与联网模型未测。</p></section></html>`
fs.writeFileSync(process.argv[3],html)
console.log('MATCH S33 home + 4 schematics + 4 PCB coordinate renderings + both reference tables')
