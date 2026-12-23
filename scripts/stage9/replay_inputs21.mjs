// Check both TEST-ONLY input sessions using the shipped workbench calculator.
import assert from 'node:assert/strict'
import {readFileSync,readdirSync} from 'node:fs'
import {join} from 'node:path'
import {calculate,delta} from '../../frontend/src/studio/receipt21.ts'
import {ledger} from '../../frontend/src/studio/lot18.ts'
const w=process.argv[2]
const read=f=>JSON.parse(readFileSync(f,'utf8'))
const tests=join(w,'step5')
for(const step of ['step3','step4']){
 const folder=join(w,step,'downloads')
 const [name]=readdirSync(folder).filter(n=>n.startsWith('CP21_record_'))
 const r=read(join(folder,name))
 const [a,b]=[r.pair.project,r.project]
 const prefix=step==='step4'?'fix2_':''
 const input=key=>read(join(tests,prefix+key+(prefix?'':'_TESTONLY')+'.json'))
 for(const p of [a,b]){
  const dir=step==='step4'?tests:join(w,p===a?'step1':'step3')
  const blank=read(join(dir,'downloads','CP18_input_'+p.sha256.slice(0,10)+'_3.json'))
  assert.deepEqual(blank,ledger(p.rows,p.sha256,3))
 }
 const pre=calculate(a,input('V0_complete')),post=calculate(b,input('V1_complete'))
 assert.equal(pre.result.status,'PENDING_REVIEW')
 assert.equal(post.result.status,'PENDING_REVIEW')
 const diff=delta(pre,post)
 assert.equal(diff.before,765000)
 assert.equal(diff.after,765000)
 assert.equal(diff.verifiedSavingsCNY,null)
 assert.equal(diff.allowPurchase,false)
 assert.throws(()=>calculate(a,input('V0_baddate')),/同日/)
 assert.throws(()=>calculate(b,input('V1_incomplete')),/对照表/)
 const partial=input('V1_complete')
 partial.mappings[0].proof=''
 const missing=calculate(b,partial).result
 assert.equal(missing.status,'INCOMPLETE')
 assert.equal(missing.total,undefined)
 console.log(step,'TEST-ONLY 76.50 -> 76.50 | bad date and truncated map rejected | missing proof INCOMPLETE')
}
