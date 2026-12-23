const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const src=path.resolve(__dirname,'../../frontend'),deps=path.join(src,'node_modules');
const folder=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'cp12-'));
const esbuild=require(path.join(deps,'esbuild'));
const file=path.join(folder,'render.cjs');
esbuild.buildSync({stdin:{contents:`
import {Editor} from './src/studio/Editor'
import {RcSheet} from './src/studio/RcSheet'
import {Reprice} from './src/studio/Reprice'
import {renderToStaticMarkup} from 'react-dom/server'
export function render(state,quote){
 return renderToStaticMarkup(<div><RcSheet data={state.graph.schematic} staticView />
 {quote&&<Reprice value={quote}/>}<Editor view={state} disabled={true} count="3" targetHz={1060}/></div>)
}`,resolveDir:src,loader:'tsx'},loader:{'.css':'empty'},nodePaths:[deps],bundle:true,platform:'node',format:'cjs',jsx:'automatic',outfile:file,define:{'process.env.NODE_ENV':'"production"'}});
const {states,quote,blocked}=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const render=require(file).render;
const pages=states.map((s,i)=>render(s,i===1?quote:undefined));
assert.equal(pages[0],pages[2]);
for (const text of ['1061.033','10k'])assert.ok(pages[0].includes(text),text);
for (const text of ['156.034','68k','C2170129','模拟单价','J1、J2','-85.28','6.75','12.75','15.75'])assert.ok(pages[1].includes(text),text);
const css=['studio','reprice','materials'].map(n=>fs.readFileSync(path.join(src,'src/studio',n+'.css'),'utf8')).join('\n');
const html='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>CostPilot · RC 收尾复核</title><style>'+css+`
main.cp{padding:3vw;max-width:1150px;margin:auto}.cp .intro{color:white;background:#103f3c;padding:25px;border-radius:16px}.cp .intro h1{margin:0 0 14px}.cp h2{margin:16px 0}.cp .stage{background:white;padding:18px;border-radius:14px;margin:15px 0}.cp .cp-edit button,.cp .cp-edit select,.cp .cp-edit input{display:none}.cp .stage .cp-edit{padding:12px}
.cp .stage .cp-edit a{pointer-events:none}.cp .stage code{overflow-wrap:anywhere}.cp .stage>details>summary{font-weight:600;font-size:16px;cursor:pointer}.cp .stage p{line-height:1.65}</style>
<main class="cp"><div class="intro"><h1>CostPilot-AI　RC 双改与撤销</h1>2026-12-23　/　S10–S12 离线收尾　/　release=false
<p>原理图与物料来自恢复的源码和工程回读，模拟三档金额来自 Muse 回传。这是 React 静态渲染，操作控件已隐藏，仅供核对显示内容。没有模拟浏览器点击。</p></div>
<div class="stage"><h2>本轮结论</h2>R1 从 10 kΩ 改为 68 kΩ，C1 同标称换型。理想截止频率降至 156.034 Hz，比目标低 85.28%。三套模拟成本每档增加 0.75 元。实际节省额未知。<p>撤销后工程原始字节和组件渲染均恢复。第二项缺少单位时返回 NEEDS_INPUT，两项均未写入。本次 Windows 复核与 Muse 回传件仅 ZIP 的创建系统标记不同，内部两个文件逐字节相同。</p></div>`+
pages.map((p,i)=>'<section class="stage"><details '+(i===1?'open':'')+'><summary>'+['01　原始工程','02　修改后和三档模拟价','03　撤销后'][i]+'</summary><p>本地工程 SHA-256　<code>'+states[i].sha256+'</code></p>'+p+'</details></section>').join('')+'</main></html>';
assert.ok(!html.includes('<script'));
fs.writeFileSync(process.argv[3],html,{flag:'wx'});fs.unlinkSync(file);fs.rmdirSync(folder);console.log('MATCH restored component markup, RC and price labels',html.length);
