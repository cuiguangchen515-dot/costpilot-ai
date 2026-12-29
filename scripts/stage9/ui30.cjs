// Render the real coordinate readers against locally generated files. No browser or network.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const base=path.resolve(__dirname,'../../frontend')
const esbuild=require(path.join(base,'node_modules/esbuild'))
const res=esbuild.buildSync({stdin:{contents:`
 import Studio from './src/studio/Studio'
 import {Board} from './src/studio/Board'
 import {Diagram} from './src/studio/Sheet18'
 import {renderToStaticMarkup as render} from 'react-dom/server'
 export function draw(x){
   return [render(<Studio/>), render(<Diagram d={x.diagram}/>),render(<Board staticView geometry={x.geometry} width={34} height={x.height}/>)]
 }`,loader:'tsx',resolveDir:base},bundle:true,platform:'node',format:'cjs',jsx:'automatic',loader:{'.css':'empty'},
 define:{'process.env.NODE_ENV':'"production"'},write:false})
const dir=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'cp30-'))
const file=path.join(dir,'render.cjs')
fs.writeFileSync(file,res.outputFiles[0].contents)
const {draw}=require(file)
fs.unlinkSync(file)
fs.rmdirSync(dir)
function read(name){return JSON.parse(fs.readFileSync(path.join(process.argv[2],name+'.json'),'utf8'))}
const yuan=v=>'¥'+(v/10000).toFixed(2)
function section(key,title,change){
 const q=read(key+'_quote'),a=read(key+1),b=read(key+2)
 function detail(v,j){
  const [home,sch,pcb]=draw(v)
  assert(home.includes('多路 RC 低通设计')&&home.includes('预览变更'))
  for(const {ref} of v.rows)assert(sch.includes('>'+ref+'<')&&pcb.includes('>'+ref+'<'))
  return `<details ${j===2?'open':''}><summary>V${j}　${j===1?'原设计':'修改后'}　·　${v.counts.parts} 件　/　${v.counts.nets} 网　/　${v.counts.tracks} 段走线　/　34 × ${v.height} mm</summary>
  <div class="views"><div>${sch}</div><div>${pcb}</div></div><code>${v.file}　 SHA-256　${v.sha256}</code></details>`
 }
 return `<article><h2>${title}</h2><p>${change}</p>
 <div class="metric">${a.counts.parts} → ${b.counts.parts} 件　  ${yuan(q.previous.total)} → ${yuan(q.current.total)}　  <small>100 套演示物料费</small></div>
 <table><tr><th>通道</th><th>每级 10 kΩ</th><th>空载截止频率 / Hz</th></tr>
 ${b.spec.map(([d,c],i)=>`<tr ${b.hz[i]===a.hz[i]?'':'class="changed"'}><td>CH${i+1}</td><td>${a.spec[i][0]} 级 × ${a.spec[i][1]} nF → ${d} 级 × ${c} nF</td><td>${a.hz[i]} → ${b.hz[i]}</td></tr>`).join('')}</table>
 ${detail(b,2)}${detail(a,1)}</article>`
}
const html=`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CostPilot AI · 多路 RC 设计复核</title><style>
body{font:16px/1.6 system-ui,"Microsoft YaHei";color:#193a39;margin:auto;max-width:1250px;padding:3vw;background:#eef4f1}
header{background:#103e3b;color:#e5f9ee}header,article{padding:clamp(18px,3vw,40px);border-radius:18px;margin-bottom:24px}article{background:#fff}
h1,h2{margin:8px 0}strong{color:#75e3bc}p{max-width:920px}table{width:100%;border-collapse:collapse;margin:20px 0}td,th{padding:8px;text-align:left;border-bottom:1px solid #e0e8e7}
.changed{background:#e2f6ed;color:#005e4a;font-weight:bold}.metric{font-size:1.35em;color:#126758}small{font-size:14px}summary{cursor:pointer;padding:14px 0;font-weight:bold}
.views{display:grid;grid-template-columns:1.7fr 1fr;gap:16px;align-items:start}.views>*{min-width:0}svg{width:100%;height:auto}.cp-rail{display:none}
code{font-size:12px;overflow-wrap:anywhere;color:#607572}@media(max-width:760px){.views{display:block}table{font-size:13px}}
</style><header><strong>COSTPILOT AI　 /　 S30 R1　 /　 2026.12.24</strong>
<h1>原理图 A4 修订版 · 两组设计</h1><p>本页 V1 和 V2 均使用修订版生成，分别表示用户改动前后。按工程实际 A4 内外框和标题栏边界绘制。展开 V1 对照原设计。PCB 图只显示走线、过孔和位号，字体与图框为预览效果。旧版两板 PCB 均已重开，四轮 DRC 各 126 项零问题。原理图原有 22 和 43 条警告，现已调整排版，R1 仍需原生补验。</p>
<strong>release=false　·　真实核价 INCOMPLETE　·　DeepSeek 仅模拟响应</strong></header>
${section('duo','01　双路板加一级','把 CH2 改成两级 10 nF。增加 R22、C22 和中间网络 MID2，CH1 保持原值。')}
${section('quad','02　四路板单独换容','把 CH3 电容改为 10 nF。只有 C31 改值，其他三路保持原值。')}
<article><h2>补验范围</h2><p>两件 R1 的原理图元件、引脚和导线端点均按 10 单位格点放置。请在嘉立创里检查全页和标题栏、原理图 DRC 及拟更新差异。PCB 飞线数仍为 UNKNOWN。</p></article><article><h2>复核范围</h2><p>空载估算使用理想电源和等值元件。两级无缓冲串接按 H(s) = 1 / (1 + 3sRC + (sRC)²) 计算，不含信号源阻抗、器差与负载。</p>
<p>演示单价按每颗电阻 0.012 元，10 nF 0.018 元，15 nF 0.036 元，接插件 0.12 元计算。接插件尚未绑定料号。未含板费、运费和贴装，不能用于采购或认定实际降本。</p></article></html>`
fs.writeFileSync(process.argv[3],html)
console.log('MATCH | Studio home + 4 schematics + 4 PCB renders, every reference present')
