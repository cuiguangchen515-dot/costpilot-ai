// Offline component smoke test with the shipped data. No browser or HTTP server.
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict')
const base=path.resolve(__dirname,'../../frontend')
const modules=path.join(base,'node_modules'), build=require(path.join(modules,'esbuild'))
const tmp=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'cp15-'))
const file=path.join(tmp,'ui.cjs')
build.buildSync({stdin:{contents:`
import {renderToStaticMarkup as render} from 'react-dom/server'
export {searchParts} from './src/studio/Desk15'
import {CostDecision,Versions,EditThread,PartsLibrary} from './src/studio/Desk15'
import Studio from './src/studio/Studio'
export function html(rc,node){
 const first=rc.simulationOnly.candidate
 const step={ref:'C1',old:{Value:first.original.mpn,Supplier:first.original.supplier,Nominal:'15n'},
 new:{Value:first.alternative.mpn,Supplier:first.alternative.supplier,Nominal:'15n'},before:first.metric,
 after:first.metric,impact:{nets:['IN','OUT','GND'],tracks:[],vias:[]}}
 return [
 render(<Studio/>),render(<PartsLibrary/>),
 render(<CostDecision result={rc.simulationOnly} tier="standard" />),
 render(<CostDecision result={rc.priceMissing} tier="guard" />),
 render(<Versions rev={{timeline:rc.versions,history:[],version:5,sha256:rc.versions[5].sha256}}/>),
 render(<EditThread events={[]} preview={{plan:step}} target={1060}/>),
 render(<EditThread events={[]} preview={{plan:{...step,channel:'CH0',steps:node.filters.slice(0,4).map(f=>({...step,ref:f.ref,channel:f.channel,after:{value:f.hz}}))}}}/>)
 ]
}`,resolveDir:base,loader:'tsx'},nodePaths:[modules],loader:{'.css':'empty'},platform:'node',format:'cjs',bundle:true,
jsx:'automatic',define:{'process.env.NODE_ENV':'"production"'},outfile:file})
const report=k=>JSON.parse(fs.readFileSync(path.join(process.argv[2],k,'report.json'),'utf8'))
const blocks=require(file).html(report('rc'),report('node'))
const tests=[['S13–S15','六层采集节点'],['34','C2170129','待绑定'],['同标称换型','0.00','模拟单价'],['TVS','不可据此下单'],['恢复 V0','恢复 V2'],['确认应用修改','C2170129'],['CH3','C13','10610.33']]
tests.forEach((labels,i)=>labels.forEach(label=>assert.ok(blocks[i].includes(label),label)))
const {searchParts}=require(file)
const parts=JSON.parse(fs.readFileSync(path.join(base,'src/studio/parts14.json'),'utf8'))
const unbound=parts.filter(p=>p.code==='UNBOUND')
assert.equal(unbound.length,20)
for(const q of ['未绑定',' 待绑定 ','UNBOUND','unbound']){
 assert.deepEqual(searchParts(q,false),unbound)
 assert.deepEqual(searchParts(q,true),[])
}
assert.deepEqual(searchParts('',false),parts)
assert.deepEqual(searchParts('',true),parts.filter(p=>p.code!=='UNBOUND'))
assert.equal(searchParts('c2170129',true).length,2)
assert.equal(searchParts('MCP3008',false).length,1)
assert.equal(searchParts('MCP3008',true).length,0)
assert.equal(searchParts('no-match-xyz',false).length,0)
console.log('PASS search 14 checks | 20 unbound / 14 recorded')
fs.unlinkSync(file);fs.rmdirSync(tmp)
console.log('PASS 7 static component states, including synthetic preview props. Browser not run.')
