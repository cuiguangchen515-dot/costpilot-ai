// Server-side rendering check. No browser, EDA, online provider or user session.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const base=path.resolve(__dirname,'../../frontend')
const esbuild=require(path.join(base,'node_modules/esbuild'))
const dir=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'cp24-'))
const file=path.join(dir,'ui.cjs')
esbuild.buildSync({stdin:{contents:`
 import Studio from './src/studio/Studio'
 import {Split26} from './src/studio/Tools27'
 import {Acquisition} from './src/studio/Acquisition18'
 import {Board} from './src/studio/Board'
 import {Diagram} from './src/studio/Sheet18'
 import {renderToStaticMarkup as render} from 'react-dom/server'
 export function draw(x){
   return [render(<Studio/>),render(<Split26 project={x} book={x.book} hashes={x.hashes}/>),
     render(<Acquisition family={x.params.id} rows={x.rows} main={x} sha={x.sha256} diagram={x.diagram}/>),
     render(<Diagram d={x.diagram}/>), render(<Board geometry={x.geometry} width={x.params.width} height={x.params.height}/>)]
 }
`,loader:'tsx',resolveDir:base},bundle:true,platform:'node',format:'cjs',jsx:'automatic',loader:{'.css':'empty'},
 define:{'process.env.NODE_ENV':'"production"'},outfile:file})
const {draw}=require(file)
fs.unlinkSync(file)
fs.rmdirSync(dir)
const out=process.argv[2]
for(const k of ['adc4','node4','adc6','node6']){
 const view=JSON.parse(fs.readFileSync(path.join(out,k+'_view.json'),'utf8'))
 const [home,plan,app,diagram,pcb]=draw(view)
 assert(home.includes('继续编辑嘉立创工程')&&home.includes('S25–S27'))
 assert(plan.includes('¥10.0000')&&home.includes('只读检查其他嘉立创工程')&&app.includes('生成易读副本'))
 assert(app.includes('按目标截止频率修改')&&app.includes('关联报价凭证')&&app.includes(view.sha256.slice(0,12)))
 assert(diagram.includes('R17 + C17')&&pcb.includes('font-size="0.9"')&&pcb.includes('工程线段和过孔坐标'))
 fs.writeFileSync(path.join(out,k+'_draw.json'),JSON.stringify([diagram,pcb.match(/<svg[^>]*aria-label="工程线段和过孔坐标"[\s\S]*?<\/svg>/)[0]]))
 console.log('UI_RENDER_PASS',k)
}
