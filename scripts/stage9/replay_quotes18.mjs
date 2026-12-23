// Node 24, local production module. All returned files are treated as JSON data.
import {readFileSync, readdirSync} from 'node:fs'
import {join} from 'node:path'
import assert from 'node:assert/strict'
import {ledger,compare} from '../../frontend/src/studio/lot18.ts'
const [samples,step]=process.argv.slice(2)
const read=f=>JSON.parse(readFileSync(f,'utf8'))
function one(dir){
  const files=readdirSync(join(step,dir)).filter(x=>x.endsWith('.json'))
  assert.equal(files.length,1)
  return read(join(step,dir,files[0]))
}
for(const {study:{target,materials}} of read(join(samples,'adc4/report.json')).projects){
  const key=target.toLowerCase()+'4'
  const {book,result}=one(key+'-quote')
  const demo=ledger(materials,book.sha256,3,true)
  const blank=ledger(materials,book.sha256,3,false)
  assert.deepEqual(demo,book)
  assert.deepEqual(compare(demo,book),result)
  assert.deepEqual(one(key+'-template-fix2'),blank)
  const older=one(key+'-template')
  assert.deepEqual(older,ledger(materials,older.sha256,3,false))
  assert.throws(()=>compare(blank,older))
  console.log(key,result.status,result.total/10000)
  if(target==='NODE'){
    for(const name of ['synthetic-empty-mappings','synthetic-filled-mappings']){
      const raw=read(join(step,name+'.json'))
      const out=one(name)
      assert.deepEqual(out.book,raw)
      assert.deepEqual(compare(blank,raw),out.result)
      console.log(name,out.result.status)
    }
    assert.throws(()=>compare(blank,read(join(step,'synthetic-date-mismatch.json'))))
    assert.throws(()=>compare(blank,read(join(step,'empty-template.json'))))
  }
}
