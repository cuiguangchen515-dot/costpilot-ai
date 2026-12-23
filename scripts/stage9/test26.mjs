// Node 24. Local fictional price sheets only. No external requests.
import {readFileSync as read,writeFileSync as write,mkdirSync} from 'node:fs'
import {join} from 'node:path'
import assert from 'node:assert/strict'
import {ledger} from '../../frontend/src/studio/lot18.ts'
import {split26} from '../../frontend/src/studio/split26.ts'
import {fingerprint} from '../../frontend/src/studio/review24.ts'
const [folder,output]=process.argv.slice(2)
mkdirSync(output,{recursive:true})
const hashes=[]
for(const key of ['A','B','map']){
 const bytes=new TextEncoder().encode('FICTIONAL S26 '+key+' test evidence only.\n')
 write(join(output,key+'.txt'),bytes)
 hashes.push(await fingerprint(bytes.buffer))
}
for(const k of ['adc4','adc6','node4','node6']){
 const dir=join(folder,k)
 const p=JSON.parse(read(join(dir,'report.json'),'utf8')).project
 const bytes=read(join(dir,p.file))
 assert.equal(await fingerprint(Uint8Array.from(bytes).buffer),'sha256:'+p.sha256)
 const x=ledger(p.rows,p.sha256,3,true)
 x.mode='INPUT'
 x.mappings.forEach((m,i)=>{m.mpn='TEST-ONLY-'+i;m.proof=hashes[2]})
 const target=x.groups.findIndex(g=>g.supplier==='C2170129')
 assert.equal(x.groups[target].required,15)
 x.vendors.forEach((v,i)=>{
  v.seller='TEST ONLY '+i
  v.evidence=hashes[i]
  v.prices.forEach((r,j)=>{
   r.unit=i?'2.00':'1.00'
   if(j===target&&!i)r.stock=10
  })
 })
 const r=split26(p,x,hashes)
 assert.equal(r.status,'PENDING_REVIEW')
 assert.equal(r.difference,100000)
 assert.equal(r.picks[target].a,10)
 assert.equal(r.picks[target].b,5)
 assert.equal(r.verifiedSavingsCNY,null)
 assert.equal(r.release,false)
 assert.equal(r.allowPurchase,false)
 assert.equal(split26(p,x,hashes.slice(0,2)).status,'INCOMPLETE')
 const y=structuredClone(x)
 y.vendors[1].prices[target].stock=5
 assert.equal(split26(p,y,hashes).whole,null)
 y.vendors[1].prices[target].stock=4
 assert.equal(split26(p,y,hashes).status,'INCOMPLETE')
 assert.throws(()=>split26({...p,sha256:'stale'},x,hashes))
 const bad=structuredClone(x)
 bad.vendors[0].date='2001-01-01'
 assert.throws(()=>split26(p,bad,hashes))
 const dup=structuredClone(x)
 dup.mappings[1].mpn=dup.mappings[0].mpn
 assert.equal(split26(p,dup,hashes).status,'INCOMPLETE')
 write(join(output,k+'_TEST_ONLY.json'),JSON.stringify(x,null,2))
 write(join(output,k+'_result.json'),JSON.stringify(r,null,2))
 console.log(k,r.whole/10000,r.total/10000,'TEST ONLY | verifiedSavingsCNY=null')
}
// Independent exhaustive enumeration of integer order sizes with two groups and shared freight.
let seed=27
function rand(n){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed%n}
const project={sha256:'a'.repeat(64),rows:['A','B'].map(ref=>({ref,model:ref,nominal:ref,footprint:'test',supplier:ref}))}
let feasible=0
for(let iteration=0;iteration<1000;iteration++){
 const n=1+rand(8),x=ledger(project.rows,project.sha256,n,true)
 for(const v of x.vendors){
  v.freight=String(rand(8))
  for(const p of v.prices)Object.assign(p,{pack:1+rand(4),moq:1+rand(3),stock:rand(13),from:1+rand(3),to:4+rand(9),unit:String(1+rand(9)),fee:String(rand(4))})
 }
 const [a,b]=x.vendors
 function options(p){
  const out=[0]
  for(let i=1;i<=p.stock;i++)if(i>=p.from&&i<=p.to&&i>=p.moq&&i%p.pack===0)out.push(i)
  return out
 }
 const cost=(p,m)=>m?Number(p.fee)+Number(p.unit)*m:0
 let best=Infinity
 for(const i of options(a.prices[0]))for(const j of options(b.prices[0])){
  if(i+j<n)continue
  for(const u of options(a.prices[1]))for(const v of options(b.prices[1])){
   if(u+v<n)continue
   best=Math.min(best,cost(a.prices[0],i)+cost(b.prices[0],j)+cost(a.prices[1],u)+cost(b.prices[1],v)
    +(i+u?Number(a.freight):0)+(j+v?Number(b.freight):0))
  }
 }
 const r=split26(project,x,[])
 if(Number.isFinite(best)){assert.equal(r.total,best*10000);feasible++}
 else assert.equal(r.status,'INCOMPLETE')
}
console.log('BRUTE_FORCE_MATCH 1000',feasible,'feasible',1000-feasible,'infeasible')
