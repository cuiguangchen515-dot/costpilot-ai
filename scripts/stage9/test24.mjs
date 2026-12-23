// Run locally with Node.js 24. All unit prices and all evidence are artificial.
import {readFileSync as read,writeFileSync as write,mkdirSync} from 'node:fs'
import {join} from 'node:path'
import assert from 'node:assert/strict'
import {calculate,simulation,delta} from '../../frontend/src/studio/receipt21.ts'
import {ledger} from '../../frontend/src/studio/lot18.ts'
import {capture24,evidence24,fingerprint,response24} from '../../frontend/src/studio/review24.ts'
const [folder,output]=process.argv.slice(2)
mkdirSync(output,{recursive:true})
const proof={}
for(const key of ['A','B','mapping']){
 const content=new TextEncoder().encode('TEST-ONLY CostPilot S24 '+key+' fictitious input, never use for purchasing.\n')
 write(join(output,key+'.txt'),content)
 proof[key]=await fingerprint(content.buffer)
}
const hashes=Object.values(proof)
function manual(p){
 const q=ledger(p.rows,p.sha256,3,true)
 q.mode='INPUT'
 q.vendors.forEach((v,i)=>{
  v.evidence=i?proof.B:proof.A
  v.seller='TEST-ONLY '+i
  v.prices.forEach((price,j)=>{
   price.unit=q.groups[j].supplier==='C2170129'?(i?'0.80':'0.50'):(i?'2.00':'1.00')
  })
 })
 for(const m of q.mappings){
  const part=p.rows.find(r=>r.ref===m.refs.split(',')[0])
  m.mpn='TEST-ONLY '+part.model;m.proof=proof.mapping
 }
 return q
}
for(const key of ['adc4','node4','adc6','node6']){
 const dir=join(folder,key)
 const r=JSON.parse(read(join(dir,'report.json'),'utf8'))
 const snap=({file,sha256,rows})=>({file,sha256,rows,archive:read(join(dir,file)).toString('base64')})
 const a=snap(r.before),b=snap(r.after)
 const record=await capture24(b,simulation(b,3,a),b.sha256,1,{project:a,run:simulation(a,3)},r.origin)
 assert.equal(record.evidence.status,'DEMO')
 assert.deepEqual(record.response.changed.map(x=>x.channel),['CH1','CH3'])
 assert.equal(record.response.status,'RESPONSE_CHANGED')
 assert.equal(record.pair.comparison.change,0)
 assert.equal(record.verifiedSavingsCNY,null)
 const x=manual(a),y=manual(b)
 const qa=calculate(a,x),qb=calculate(b,y)
 const test=await capture24(b,qb,b.sha256,1,{project:a,run:qa},r.origin,hashes)
 assert.equal(test.pair.comparison.change,-30000)
 assert.equal(test.evidence.status,'FILES_LINKED_PENDING_REVIEW')
 assert.equal(test.evidence.documentsVerified,false)
 assert.equal(test.response.status,'RESPONSE_CHANGED')
 assert.equal(test.realQuote,'INCOMPLETE')
 assert.equal(test.verifiedSavingsCNY,null)
 assert.equal(test.allowPurchase,false)
 assert.equal(test.release,false)
 assert.equal(test.result.status,'PENDING_REVIEW')
 assert.equal(evidence24([x,y],hashes.slice(1)).status,'INCOMPLETE')
 assert.equal(evidence24([x,y],[]).missing.length,x.mappings.length+y.mappings.length+4)
 assert.throws(()=>evidence24([x,y],['no']))
 assert.throws(()=>calculate(a,y))
 assert.throws(()=>delta(qa,simulation(b,3)))
 const mismatch=structuredClone(x)
 mismatch.vendors.forEach(v=>v.date='2000-01-02')
 assert.throws(()=>delta(calculate(a,mismatch),qb))
 const incomplete=structuredClone(y)
 incomplete.mappings[0].proof=''
 assert.equal(calculate(b,incomplete).result.status,'INCOMPLETE')
 const same=structuredClone(a.rows)
 same.find(i=>i.ref==='C17').model='TEST'
 assert.equal(response24(a.rows,same).status,'SAME_NOMINAL_RESPONSE')
 assert.equal(response24(undefined,b.rows).status,'SINGLE_VERSION')
 assert.throws(()=>response24(a.rows,b.rows.slice(1)))
 await assert.rejects(()=>capture24({...b,archive:a.archive},qb,b.sha256,1))
 write(join(output,key+'_demo.json'),JSON.stringify(record,null,2))
 write(join(output,key+'_test.json'),JSON.stringify(test,null,2))
 if(key==='adc4'){
  write(join(output,'V0_TEST_ONLY.json'),JSON.stringify(x,null,2))
  write(join(output,'V1_TEST_ONLY.json'),JSON.stringify(y,null,2))
 }
 console.log(key,record.result.total/10000,'DEMO | test delta',test.pair.comparison.change/10000,'RESPONSE_CHANGED | verifiedSavingsCNY=null')
}
