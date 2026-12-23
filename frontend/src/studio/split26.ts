import {compare,ledger,type Ledger} from './lot18.ts'
import type {Snapshot} from './receipt21.ts'
import {evidence24} from './review24.ts'

type Pick={index:number,a:number,b:number,material:number,fees:number}
type Path={cost:number,picks:Pick[]}
type Price=Ledger['vendors'][number]['prices'][number]
// Numbers are prevalidated by compare(). All amounts remain integer 0.0001 CNY.
function units(s:string){
 const [whole,frac='']=s.split('.')
 return Number(whole)*10000+Number(frac.padEnd(4,'0'))
}
const floorOrder=(p:Price,n:number)=>Math.ceil(Math.max(p.moq,p.from,n)/p.pack)*p.pack
const cap=(p:Price)=>Math.min(p.stock,p.to)

// For fixed A, adding any more B than the minimum feasible pack strictly increases cost.
// Keep one optimum per channel mask so shared freight is charged only once per channel.
function choices(index:number,n:number,a:Price,b:Price){
 const ua=units(a.unit),ub=units(b.unit),fa=units(a.fee),fb=units(b.fee)
 const best=new Map<number,Pick>()
 function offer(x:number,y:number){
  if(x>cap(a)||y>cap(b)||x+y<n)return
  const mask=(x?1:0)+(y?2:0)
  const material=x*ua+y*ub,fees=(x?fa:0)+(y?fb:0)
  const prev=best.get(mask)
  if(!prev||material+fees<prev.material+prev.fees)best.set(mask,{index,a:x,b:y,material,fees})
 }
 offer(0,floorOrder(b,n));offer(floorOrder(a,n),0)
 for(let x=floorOrder(a,Math.max(1,n-cap(b)));x<n&&x<=cap(a);x+=a.pack)
  offer(x,floorOrder(b,n-x))
 return best
}

export function split26(project:Snapshot,book:Ledger,hashes:string[]){
 const base=ledger(project.rows,project.sha256,book.boards,book.mode==='DEMO')
 const whole=compare(base,book)
 const proof=evidence24([book],hashes)
 const meta={format:'CP26_SPLIT',sha256:project.sha256,boards:book.boards,mode:book.mode,
  sameBOM:true,allowPurchase:false,release:false,verifiedSavingsCNY:null,realQuote:'INCOMPLETE',proof}
 function blocked(reason:string){return {...meta,status:'INCOMPLETE' as const,reason}}
 if(whole.unresolved.length)return blocked('物料映射不完整')
 if(book.mode==='INPUT'){
  if(proof.missing.length)return blocked('请关联全部报价和适配凭证')
  if(book.vendors[0].evidence===book.vendors[1].evidence)return blocked('两家报价需分别提供凭证')
  const seen=new Set<string>()
  for(const g of base.groups){
   const id=(g.supplier||book.mappings.find(m=>m.refs===g.refs.join(','))?.mpn||'').trim().toUpperCase()
   if(!id||seen.has(id))return blocked('料号重复或缺失，需先核对共用库存')
   seen.add(id)
  }
 }
 if(base.groups.reduce((n,g)=>n+g.required,0)>500000)return blocked('超出拆分核算规模')
 const freight=book.vendors.map(v=>units(v.freight))
 let states=new Map<number,Path>([[0,{cost:0,picks:[]}]])
 for(const [i,g] of base.groups.entries()){
  const options=choices(i,g.required,book.vendors[0].prices[i],book.vendors[1].prices[i])
  if(!options.size)return blocked(g.refs.join('、')+' 两家合计库存或适用区间不足')
  const next=new Map<number,Path>()
  for(const [mask,path] of states)for(const [used,pick] of options){
   const key=mask|used
   const cost=path.cost+pick.material+pick.fees+((used&1)&&!(mask&1)?freight[0]:0)+((used&2)&&!(mask&2)?freight[1]:0)
   if(!Number.isSafeInteger(cost))throw Error('合计超出精度范围')
   const prev=next.get(key)
   if(!prev||cost<prev.cost)next.set(key,{cost,picks:[...path.picks,pick]})
  }
  states=next
 }
 const [mask,best]=[...states].sort(([i,a],[j,b])=>a.cost-b.cost||i-j)[0]
 const prior=whole.status==='INCOMPLETE'?null:whole.total
 if(prior!==null&&best.cost>prior)throw Error('整组基线校验失败')
 return {...meta,status:book.mode==='DEMO'?'SIMULATION_ONLY' as const:'PENDING_REVIEW' as const,
  total:best.cost,whole:prior,difference:prior===null?null:prior-best.cost,
  freight:(mask&1?freight[0]:0)+(mask&2?freight[1]:0),picks:best.picks}
}
