// Offline review of the C5 workbench. Render only the actual readback snapshots.
const fs = require('node:fs'), path = require('node:path')
const React = require('react'), {renderToStaticMarkup} = require('react-dom/server')
const folder = path.resolve(process.argv[2] || path.join(__dirname,'../results/c5'))
const flow = JSON.parse(fs.readFileSync(path.join(folder,'flow.json'),'utf8'))
if(flow.mode!=='OFFLINE_HTTP_MOCK'||flow.originalSheet?.hz!==1061.033||
   flow.geometry?.schematic?.hz!==1061.033||flow.impact?.new?.Supplier!=='C2170129'||flow.impact?.old?.Supplier!=='C6261804'||flow.missingQuote?.status!=='QUOTE_INCOMPLETE'||flow.release!==false||
   flow.archiveUndo!=='MATCH'||flow.quoteUndo!=='MATCH')throw Error('Expected completed C5 RC fixture')
const out = require('esbuild').buildSync({absWorkingDir:__dirname,write:false,platform:'node',bundle:true,
  format:'cjs',packages:'external',jsx:'automatic',stdin:{resolveDir:__dirname,contents:
    "export {Board} from './src/studio/Board';export {RcSheet} from './src/studio/RcSheet'"}}).outputFiles[0]
const temp=fs.mkdtempSync(path.join(__dirname,'review-')), mod=path.join(temp,'sheet.cjs')
let Board,RcSheet
try {
  fs.writeFileSync(mod,out.contents)
  ;({Board,RcSheet}=require(mod))
} finally { if(fs.existsSync(mod)) fs.unlinkSync(mod); fs.rmdirSync(temp) }
const render=(component,props)=>renderToStaticMarkup(React.createElement(component,{...props,staticView:true}))
const board=render(Board,{geometry:flow.geometry,width:27,height:16})
const sheet=data=>render(RcSheet,{data})
const html=`<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';img-src data:">
<title>CostPilot · C5 同标称换型</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#eff4f3;color:#143638;font:16px/1.6 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1000px;margin:auto;padding:30px 22px 60px}header,.cp-rail,.tabs,.facts{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{border-bottom:1px solid #cadaD7;padding-bottom:16px;letter-spacing:.3px}
small,summary{font-size:14px;color:#466461}h1{font-size:30px;line-height:1.3;margin:24px 0 8px}p{margin:8px 0}
.panel,details{border:1px solid #cfdedb;border-radius:16px;background:white;padding:22px;margin-top:18px;box-shadow:0 5px 22px #1c484509}
.tabs{justify-content:flex-start;margin-bottom:16px}
.tabs label{font-weight:600;border:1px solid #bfd5d1;border-radius:9px;padding:9px 16px;cursor:pointer}
input{position:absolute;opacity:0;pointer-events:none}
#base:checked~.tabs label:first-child,#changed:checked~.tabs label:last-child{color:white;border-color:#126954;background:#126954}
#base:focus-visible~.tabs label:first-child,#changed:focus-visible~.tabs label:last-child{outline:3px solid #f28a32}
#base:checked~.changed,#changed:checked~.base{display:none}
.cp-schematic{border-radius:10px}.cp-schematic b{font-size:20px;color:#136f58}
.status{background:#e3f4ef;color:#0b5846;padding:13px 16px;border-radius:8px;margin:14px 0 0}
.changed .status{background:#fff0d8;color:#87460e}
.facts{margin-top:18px}.facts div{flex:1;min-width:150px}h2{font-size:19px;margin:0 0 12px}
.facts b{font-size:17px;display:block}summary{font-size:16px;font-weight:650;cursor:pointer;color:#14644e}
.cp-board{background:#123b34;color:white;padding:14px;border-radius:12px;margin-top:15px}
.cp-diagram{max-height:390px;width:100%;display:block}.cp-board-note{font-size:13px;color:#c3dbd5;text-align:center}
footer{margin:22px 0;font-size:13px;color:#4c6865}code{overflow-wrap:anywhere}img{max-width:100%}
@media(max-width:600px){main{padding:18px 10px}.panel,details{padding:12px}.tabs label{font-size:14px;padding:8px}.tabs{gap:5px}h1{font-size:24px}.cp-schematic{padding:5px!important}.cp-schematic small{font-size:12px}}
</style></head><body><main>
<header><strong>CostPilot AI　 /　 S9.9 C5</strong><small>离线工程复核　·　27 × 16 mm</small></header>
<h1>更换 C1，保留 15 nF 和理想截止频率</h1>
<p>需求 1,060 Hz。离线工作台执行“把 C1 换成 C0603C153K1RACTU”。切换查看两份工程的原理图回读，图上仍显示 15n，型号和料号随工程变化。</p>
<div class="panel">
<input type="radio" name="variant" id="base" checked><input type="radio" name="variant" id="changed">
<div class="tabs"><label for="base">原方案 · 村田</label><label for="changed">评审候选 · KEMET</label></div>
<div class="base">${sheet(flow.originalSheet)}<p class="status">GRM188R72A153MAC4D · C6261804 · ±20%。C4 快照中缺货。</p></div>
<div class="changed">${sheet(flow.geometry.schematic)}<p class="status">C0603C153K1RACTU · C2170129 · ±10%。库存、装配适配性及价格待核实。</p></div>
<div class="facts"><div><small>IN</small><b>J1.1 → R1.1</b></div><div><small>OUT</small><b>R1.2 → C1.1、J2.1</b></div><div><small>GND</small><b>J1.2、C1.2、J2.2</b></div></div>
</div>
<details><summary>检查 PCB 走线与器件位置</summary>${board}<p>两版共用同一套 PCB 几何。4 个器件、8 个焊盘、13 段走线、4 个过孔。预览未绘制覆铜与焊盘。</p></details>
<div class="panel"><h2>换型后发生了什么</h2>
<p>两版均为 10 kΩ、15 nF，理想截止频率 1061.033 Hz。只计入电阻 ±1% 和电容初始容差，原方案约 875 至 1340 Hz，候选约 955 至 1191 Hz。这是理想元件的极限估算，未计入偏压、温度、负载或源阻抗。</p>
<p>原理图、PCB 物料属性、器件库与 BOM 已回读。编辑后撤销，原件字节和演示报价恢复。无真实报价时总额留空。</p>
<p class="status">禁止据此下单　·　封装适配与功能等效待核实</p>
<p>工程保留 0.90 × 0.95 mm 焊盘，间隙 0.65 mm。KEMET 商用 X7R 表 3 的 0603 B 级图形为 0.95 × 1.00 mm，间隙 0.80 mm。该对比仅作差异提示。</p>
<p><a href="https://www.lcsc.com/product-detail/C2170129.html">立创料号目录</a>　·　<a href="https://content.kemet.com/datasheets/KEM_C1002_X7R_SMD.pdf#page=12">KEMET 表 3</a></p></div>
<div class="panel"><h2>待嘉立创原生复核</h2>
<p>以上是工作台组件绘制的回读预览。请仅复验新候选 C1 的原生物料属性、网表和双轮 DRC。</p>
<p>J1 和 J2 尚未绑定具体料号。有效报价与制造适配性仍待核实。</p></div>
<footer>CostPilot · 2026-12-22　 /　 nativeDRC = NOT_RUN　 /　 release = false</footer>
</main></body></html>`
fs.writeFileSync(path.join(folder,'CostPilot_RC_C5.html'),html)
