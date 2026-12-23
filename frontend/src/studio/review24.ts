import {capture, type Snapshot,type Quote} from './receipt21.ts'
import type {Ledger} from './lot18.ts'

export type Origin={sha256:string,profile:string,pins:number,cacheRemoved:number,design:'MATCH',nativeDRC:'NOT_INHERITED'}
type Rows=Snapshot['rows']
function measures(rows:Rows){
 const entries=new Map(rows.map(row=>[row.ref,row]))
 if(entries.size!==rows.length)throw Error('位号重复')
 const rc=rows.length===4&&['J1','J2','C1','R1'].every(k=>entries.has(k))
 if(!rc&&![25,42].includes(rows.length))throw Error('未支持的滤波网络')
 return Array.from({length:rc?1:8},(_,i)=>{
  const suffix=rc?'1':String(i+10)
  const r=entries.get('R'+suffix)?.nominal,c=entries.get('C'+suffix)?.nominal
  if(!r||!(rc?(r==='10k'||r==='68k'):r==='1k')||!(c==='10n'||c==='15n'))throw Error('滤波规格不在目录中')
  const tau=Number(r.slice(0,-1))*1000*Number(c.slice(0,-1))*1e-9
  return {channel:rc?'RC':'CH'+i,hz:Number((1/(2*Math.PI*tau)).toFixed(3))}
 })
}
export function response24(before:Rows|undefined,after:Rows){
 const current=measures(after)
 const original=before&&measures(before)
 if(original&&original.length!==current.length)throw Error('功能组合不一致')
 const changed=current.flatMap((x,i)=>original&&original[i].hz!==x.hz?
  [{channel:x.channel,fromHz:original[i].hz,toHz:x.hz}]:[])
 const changedParts=before?after.filter(x=>{
  const y=before.find(r=>r.ref===x.ref)
  if(!y||x.footprint!==y.footprint)throw Error('位号或封装不一致')
  return x.model!==y.model||x.nominal!==y.nominal||x.supplier!==y.supplier
 }).map(x=>x.ref):[]
 return {status:!before?'SINGLE_VERSION':changed.length?'RESPONSE_CHANGED':'SAME_NOMINAL_RESPONSE',
  current,changed,changedParts,equivalence:'UNVERIFIED',verifiedSavingsCNY:null,allowPurchase:false}
}
export async function fingerprint(bytes:ArrayBuffer){
 return 'sha256:'+Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),n=>n.toString(16).padStart(2,'0')).join('')
}
export function evidence24(books:Ledger[],hashes:string[]){
 if(!books.length||books.some(x=>x.mode!==books[0].mode))throw Error('报价模式不一致')
 if(hashes.length>64||hashes.some(x=>!/^sha256:[a-f0-9]{64}$/.test(x)))throw Error('文件摘要无效')
 const demo=books[0].mode==='DEMO'
 const missing:string[]=[],linked=new Set<string>()
 const slots=books.flatMap((b,i)=>[
  ...b.vendors.map((v,j)=>({label:(i?'V0':'当前版')+' 渠道 '+(j?'B':'A'),proof:v.evidence})),
  ...b.mappings.map(m=>({label:(i?'V0':'当前版')+' '+m.refs,proof:m.proof}))])
 if(!demo)for(const s of slots){
  if(typeof s.proof==='string'&&hashes.includes(s.proof))linked.add(s.proof)
  else missing.push(s.label)
 }
 return {status:demo?'DEMO':missing.length?'INCOMPLETE':'FILES_LINKED_PENDING_REVIEW',
  missing,linked:[...linked].sort(),documentsVerified:false,realQuote:'INCOMPLETE'}
}
export async function capture24(project:Snapshot,run:Quote,source:string,version:number,
 prior?:{project:Snapshot,run:Quote},origin?:Origin,hashes:string[]=[]){
 const core=await capture(project,run,source,version,prior)
 if(origin&&(!/^[a-f0-9]{64}$/.test(origin.sha256)||origin.design!=='MATCH'||origin.nativeDRC!=='NOT_INHERITED'))throw Error('来源无效')
 return {...core,format:'CP24_RECORD',origin,
  response:response24(prior?.project.rows,project.rows),
  evidence:evidence24(prior?[run.book,prior.run.book]:[run.book],hashes)}
}
