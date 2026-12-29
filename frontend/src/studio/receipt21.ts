import {ledger,compare,type Ledger} from './lot18.ts'
import type {Readback} from './Materials'

export type Snapshot={file:string,sha256:string,archive:string,rows:Readback['rows']}
export type Quote={book:Ledger,result:ReturnType<typeof compare>}
type Group=Ledger['groups'][number]
const key=(g:Group)=>JSON.stringify([g.model,g.nominal,g.footprint,g.supplier])
const fail=(msg:string):never=>{throw new Error(msg)}
const digest=async (b:Uint8Array<ArrayBuffer>)=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b)),x=>x.toString(16).padStart(2,'0')).join('')
export async function checked(project:Snapshot){
 const bytes=Uint8Array.from(atob(project.archive),c=>c.charCodeAt(0))
 if(!/^[A-Za-z0-9_-]+\.epro2$/.test(project.file)||await digest(bytes)!==project.sha256)
  fail('工程内容与摘要不一致，请重新读取。')
 return bytes
}
export function calculate(project:Snapshot,book:Ledger){
 if(!['INPUT','DEMO'].includes(book.mode))return fail('核价模式无效。')
 const base=ledger(project.rows,project.sha256,book.boards,book.mode==='DEMO')
 return {book,result:compare(base,book)}
}
// Preserve the V0 unit price of every unchanged material, even if grouping order changes.
export function simulation(project:Snapshot,boards:number,initial?:Snapshot){
 const book=ledger(project.rows,project.sha256,boards,true)
 if(initial){
  const old=ledger(initial.rows,initial.sha256,boards,true)
  book.groups.forEach((g,i)=>{
   const j=old.groups.findIndex(h=>key(h)===key(g))
   if(j>=0)book.vendors.forEach((v,k)=>{v.prices[i].unit=old.vendors[k].prices[j].unit})
  })
 }
 return calculate(project,book)
}
export function delta(a:Quote,b:Quote){
 const x=a.book,y=b.book
 if(x.mode!==y.mode||x.boards!==y.boards||x.sha256===y.sha256) return fail('请使用同模式、同套数的不同版本。')
 if(a.result.status==='INCOMPLETE'||b.result.status==='INCOMPLETE')return fail('证据或库存不全，无法对照。')
 for(const [i,v] of x.vendors.entries()){
  const w=y.vendors[i]
  if(v.seller!==w.seller||v.delivery!==w.delivery||v.date!==w.date||v.freight!==w.freight)
   return fail('两版的渠道、日期、交付条件和运费须一致。')
  for(const [j,g] of x.groups.entries()){
   const k=y.groups.findIndex(h=>key(h)===key(g))
   if(k<0)continue
   const p=v.prices[j],q=w.prices[k]
   if(p.unit!==q.unit||p.pack!==q.pack||p.moq!==q.moq||p.stock!==q.stock||p.from!==q.from||p.to!==q.to||p.fee!==q.fee)
    return fail('相同物料报价条件有变，请统一后再对照。')
   if(!g.supplier&&x.mappings.find(m=>m.refs===g.refs.join(','))?.mpn!==y.mappings.find(m=>m.refs===y.groups[k].refs.join(','))?.mpn)
    return fail('相同物料的待核实型号变更。')
  }
 }
 return {before:a.result.total,after:b.result.total,change:b.result.total-a.result.total,
  mode:x.mode,verifiedSavingsCNY:null,allowPurchase:false,release:false}
}
export async function capture(project:Snapshot,run:Quote,source:string,version:number,prior?:{project:Snapshot,run:Quote}){
 await checked(project)
 const fresh=calculate(project,run.book)
 if(JSON.stringify(fresh.result)!==JSON.stringify(run.result))return fail('比价结果已变。')
 let pair
 if(prior){
  await checked(prior.project)
  const original=calculate(prior.project,prior.run.book)
  pair={project:prior.project,...original,comparison:delta(original,fresh)}
 }
 return {format:'CP21_RECORD',project,source,version,...fresh,pair,nativeDRC:'NOT_RUN',realQuote:'INCOMPLETE',
  verifiedSavingsCNY:null,allowPurchase:false,release:false}
}
