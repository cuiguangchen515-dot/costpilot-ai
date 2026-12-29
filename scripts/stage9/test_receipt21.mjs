// Same code as the React workbench. Node 24, no packages or network required.
import {readFileSync as read,writeFileSync as write,mkdirSync} from 'node:fs'
import {join} from 'node:path'
import assert from 'node:assert/strict'
import {capture,simulation,calculate,delta} from '../../frontend/src/studio/receipt21.ts'
import {capture24} from '../../frontend/src/studio/review24.ts'
import {ledger} from '../../frontend/src/studio/lot18.ts'
const load=p=>JSON.parse(read(p,'utf8'))
const [folder,dest]=process.argv.slice(2)
async function replay(r){
 const {project,source,version,pair,book}=r
 assert(Number.isSafeInteger(version)&&version>=0&&/^[0-9a-f]{64}$/.test(source))
 const current=calculate(project,book)
 const prior=pair?{project:pair.project,run:calculate(pair.project,pair.book)}:undefined
 if(pair)assert.equal(source,project.sha256)
 if(book.mode==='DEMO'){
  assert.deepEqual(current,simulation(project,book.boards,pair?.project))
  if(prior)assert.deepEqual(prior.run,simulation(prior.project,book.boards))
 }
 const data=r.format==='CP24_RECORD'?
  await capture24(project,current,source,version,prior,r.origin,r.evidence.linked):
  await capture(project,current,source,version,prior)
 assert.deepEqual(r,JSON.parse(JSON.stringify(data)))
}
if(folder==='record'){
 await replay(load(dest))
 console.log('MATCH recorded engineering bytes and recalculated quotation | release=false')
}else{
 mkdirSync(dest,{recursive:true})
 for(const name of ['adc4','node4','adc6','node6']){
  const dir=join(folder,name),r=load(join(dir,'report.json'))
  const snap=({file,rows,sha256})=>({file,sha256,archive:read(join(dir,file)).toString('base64'),rows})
  const a=snap(r.before),b=snap(r.after)
  const old=simulation(a,3),now=simulation(b,3,a)
  const pair=await capture(b,now,b.sha256,1,{project:a,run:old})
  await replay(pair)
  write(join(dest,name+'.json'),JSON.stringify(pair,null,2))
  // Local synthetic inputs model the hand-filled path. Never real evidence.
  function manual(project,quote){
   const input=structuredClone(quote.book)
   input.mode='INPUT'
   input.vendors.forEach((v,i)=>{v.evidence='TEST-ONLY-'+i;v.seller='TEST-'+i})
   assert.equal(calculate(project,input).result.status,'INCOMPLETE')
   for(const m of input.mappings){
    const row=project.rows.find(x=>x.ref===m.refs.split(',')[0])
    m.mpn='TEST-'+row.model;m.proof='TEST-ONLY'
   }
   return input
  }
  const first=manual(a,old),second=manual(b,now)
  const pre=calculate(a,first),post=calculate(b,second)
  assert.equal(post.result.status,'PENDING_REVIEW')
  assert.equal(delta(pre,post).verifiedSavingsCNY,null)
  assert.equal(post.result.allowPurchase,false)
  assert.throws(()=>calculate(b,first))
  assert.throws(()=>delta(pre,now))
  assert.throws(()=>delta(old,simulation(b,4,a)))
  assert.throws(()=>calculate(b,ledger(b.rows,b.sha256,3)))
  for(const change of [
    q=>q.vendors.forEach(v=>v.date='2000-01-02'),
    q=>q.vendors.forEach(v=>v.delivery='OTHER'),
    q=>q.vendors[0].freight='9.00',
    q=>q.vendors[0].prices[0].unit='2.30',
    q=>q.vendors[0].prices[0].pack=4,
    q=>q.vendors[0].taxIncluded=false,
    q=>q.mappings[0].mpn='OTHER',
    q=>q.vendors[1].date='2000-01-02',
    q=>q.groups[0].required++,
    q=>q.vendors.forEach(v=>v.prices[0].stock=0)
  ]){
   const t=structuredClone(second);change(t)
   assert.throws(()=>delta(pre,calculate(b,t)))
  }
  for(const change of [
   q=>q.project.archive=a.archive,
   q=>q.pair.project.archive=b.archive,
   q=>q.result.total++,
   q=>q.project.rows[0].model='OTHER',
   q=>q.pair.comparison.change++,
   q=>q.release=true
  ]){
   const t=structuredClone(pair);change(t)
   await assert.rejects(()=>replay(t))
  }
  if(name==='adc4'){
   write(join(dest,'TEST_ONLY_V0.json'),JSON.stringify(first,null,2))
   write(join(dest,'TEST_ONLY_V1.json'),JSON.stringify(second,null,2))
  }
  console.log(name,pair.pair.comparison.before/10000,pair.pair.comparison.after/10000,'DEMO | 20 rejections | release=false')
 }
}
