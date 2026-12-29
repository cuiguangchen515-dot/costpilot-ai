// Compare the production allocation with exhaustive choices on small synthetic ledgers.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const base=path.resolve(__dirname,'../../frontend')
const esbuild=require(path.join(base,'node_modules/esbuild'))
const dir=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'cp18-'))
const f=path.join(dir,'check.cjs')
esbuild.buildSync({stdin:{contents:`
 export {compare,ledger,yuan} from './src/studio/lot18'
 import {Acquisition} from './src/studio/Acquisition18'
 import {renderToStaticMarkup} from 'react-dom/server'
 export function render(family,rows,sha,file,archive){
   return renderToStaticMarkup(<Acquisition family={family} rows={rows} sha={sha} main={{rows,sha256:sha,file,archive}}/>)
 }
`,loader:'tsx',resolveDir:base},bundle:true,platform:'node',format:'cjs',jsx:'automatic',loader:{'.css':'empty'},
 define:{'process.env.NODE_ENV':'"production"'},outfile:f})
const {compare,ledger,yuan,render}=require(f)
fs.unlinkSync(f);fs.rmdirSync(dir)
const folder=process.argv[2]
const summary=[]
for(const key of ['adc4','adc6','node4','node6']){
 const report=JSON.parse(fs.readFileSync(path.join(folder,key,'report.json'),'utf8'))
 for(const obj of report.projects){
  const {target,materials}=obj.study,h=obj.sha256
  const bytes=fs.readFileSync(path.join(folder,key,obj.file))
  assert.equal(require('node:crypto').createHash('sha256').update(bytes).digest('hex'),h)
  const html=render(target,materials,h,obj.file,bytes.toString('base64'))
  assert(html.includes(h.slice(0,12))&&html.includes('同一 BOM')&&html.includes('生成分区排版副本'))
  assert.equal(html.includes('扩成同层'),target==='ADC')
  const demo=ledger(materials,h,3,true)
  const result=compare(demo,demo)
  assert.equal(result.status,'SIMULATION_ONLY')
  assert.equal(result.verifiedSavingsCNY,null)
  assert.equal(result.total,10000*(materials.length*3+3))
  assert.equal(result.mask,3)
  const input=ledger(materials,h,3)
  assert.throws(()=>compare(input,demo))
  const offered={...demo,mode:'INPUT'}
  assert.equal(compare(input,offered).status,'INCOMPLETE')
  offered.mappings.forEach(r=>{r.mpn='TEST-'+r.refs;r.proof='TEST-ONLY'})
  const priced=compare(input,offered)
  assert.equal(priced.status,'PENDING_REVIEW')
  assert.equal(priced.allowPurchase,false)
  for(const change of [
    t=>t.boards++,t=>t.sha256='mismatch',t=>t.groups.reverse(),t=>t.vendors[1].date='2000-01-02',
    t=>t.vendors[1].seller=t.vendors[0].seller,t=>t.vendors[0].delivery='changed',t=>t.vendors[0].taxIncluded=false,
    t=>t.vendors[0].prices.reverse(),t=>t.vendors[1].prices[0].pack=0,t=>t.vendors[0].prices[0].unit='0',
    t=>t.vendors[1].prices[0].unit='0.00001',t=>t.vendors[0].prices[0].fee='-1',t=>t.vendors[0].prices[0].moq=1.2,
    t=>t.vendors[0].evidence='',t=>t.vendors[1].prices[0].stock=-1,t=>t.vendors[0].prices.pop()
  ]){const m=structuredClone(offered);change(m);assert.throws(()=>compare(input,m))}
  for(const v of offered.vendors)v.prices[0].stock=0
  assert.equal(compare(input,offered).status,'INCOMPLETE')
  summary.push({file:obj.file,sha256:h,groups:demo.groups.length,unbound:demo.mappings.length,
   a:yuan(result.channelA),b:yuan(result.channelB),split:yuan(result.total),mode:result.status})
 }
}
const test=ledger(Array.from({length:5},(_,i)=>({ref:'C'+i,model:'model'+i,nominal:'10n',supplier:'C'+i,footprint:'test'})),'test',3,true)
for(let j=0;j<128;j++){
 const book=structuredClone(test)
 for(const [i,v] of book.vendors.entries()){
  v.freight=String((j+3*i)%9)
  v.prices.forEach((p,k)=>Object.assign(p,{unit:String((3*k+5*i+j)%7+1),moq:1+(j+k)%6,
   pack:1+(i+k+j)%5,from:1+(i+j)%5,to:9,stock:(j+k+3*i)%11===0?0:10,fee:String(i)}))
 }
 let best=Infinity
 for(let m=0;m<32;m++){
  let cost=0,used=new Set()
  for(let k=0;k<5;k++){
   const i=m>>k&1,v=book.vendors[i],p=v.prices[k]
   let n=3
   while(n<p.moq||n<p.from||n%p.pack)n++
   if(n>p.to||n>p.stock){cost=Infinity;break}
   cost+=n*Number(p.unit)+Number(p.fee)+(used.has(i)?0:Number(v.freight));used.add(i)
  }
  best=Math.min(best,cost)
 }
 const actual=compare(test,book)
 if(best===Infinity)assert.equal(actual.status,'INCOMPLETE')
 else assert.equal(actual.total,best*10000)
}
console.log(JSON.stringify({samples:summary,exhaustiveCases:128,invalidPerSample:16,release:false,verifiedSavingsCNY:null},null,2))
