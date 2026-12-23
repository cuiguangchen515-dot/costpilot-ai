import type {Readback} from './Materials'
type Group={refs:string[],model:string,nominal:string,supplier:string,footprint:string,required:number}
type Price={refs:string,unit:string,moq:number,pack:number,stock:number,from:number,to:number,fee:string}
type Vendor={seller:string,date:string,taxIncluded:boolean,delivery:string,freight:string,evidence:string,prices:Price[]}
export type Ledger={format:string,sha256:string,boards:number,mode:'INPUT'|'DEMO',groups:Group[],mappings:{refs:string,mpn:string,proof:string}[],vendors:Vendor[]}
type Pick={index:number,channel:string,buy:number,amount:number}
type Path={cost:number,picks:Pick[]}
export function ledger(rows:Readback['rows'],sha256:string,boards:number,demo=false):Ledger{
 const groups:Group[]=[]
 for(const {ref,model,nominal,supplier,footprint} of rows){
  let g=groups.find(x=>x.model===model&&x.nominal===nominal&&x.supplier===supplier&&x.footprint===footprint)
  if(!g){g={refs:[],model,nominal,supplier,footprint,required:0};groups.push(g)}
  g.refs.push(ref);g.required+=boards
 }
 const vendors=[0,1].map(i=>({seller:demo?'模拟渠道 '+(i?'B':'A'):'',date:demo?'2000-01-01':'',
  taxIncluded:demo,delivery:demo?'模拟同一收货地':'',freight:demo?'1.50':'',evidence:demo?'SYNTHETIC':'',
  prices:groups.map((g,j)=>({refs:g.refs.join(','),unit:demo?((i+j)%2?'2.00':'1.00'):'',moq:1,pack:1,stock:demo?999999:0,
    from:1,to:demo?999999:0,fee:demo?'0.00':''}))}))
 return {format:'CP18_CNY',sha256,boards,mode:demo?'DEMO':'INPUT',groups,mappings:groups.filter(g=>!g.supplier).map(g=>({refs:g.refs.join(','),mpn:'',proof:''})),vendors}
}
function check(v:unknown,msg:string):asserts v{if(!v)throw Error(msg)}
function qty(n:number,min=1){return Number.isSafeInteger(n)&&n>=min&&n<=999999}
function money(s:string,positive=false){
 check(typeof s==='string'&&/^(0|[1-9]\d{0,3})(\.\d{1,4})?$/.test(s),'金额需用十进制字符串，最多四位小数且小于 10000 元。')
 const [a,b='']=s.split('.')
 const n=Number(a)*10000+Number(b.padEnd(4,'0'))
 check(!positive||n>0,'单价必须大于零。')
 return n
}
export const yuan=(n:number)=>Math.floor(n/10000)+'.'+String(n%10000).padStart(4,'0')
const common={realQuote:'INCOMPLETE',verifiedSavingsCNY:null,allowPurchase:false,release:false}
export function compare(base:Ledger,book:Ledger){
 check(book?.format===base.format&&book.sha256===base.sha256&&book.boards===base.boards&&book.mode===base.mode&&
  qty(base.boards)&&base.boards<=9999&&base.groups.length>0&&base.groups.length<=64,'请使用当前工程与套数对应的报价模板。')
 check(Array.isArray(book.groups)&&book.groups.length===base.groups.length&&base.groups.every((g,i)=>{
  const h=book.groups[i]
  return h&&Object.keys(g).every(k=>JSON.stringify(g[k as keyof Group])===JSON.stringify(h[k as keyof Group]))
 }),'物料、用量或顺序已变，请重新下载模板。')
 const missing=base.groups.filter(g=>!g.supplier).flatMap(g=>g.refs)
 check(Array.isArray(book.mappings)&&book.mappings.length===base.mappings.length,'缺少待绑定物料对照表。')
 const unresolved=base.mappings.filter((m,i)=>{
  const input=book.mappings[i]
  check(input?.refs===m.refs,'物料对照表顺序不符。')
  return [input.mpn,input.proof].some(t=>typeof t!=='string'||!t.trim()||t.length>240)
 }).map(m=>m.refs)
 const context={...common,unresolved,sha256:base.sha256,boards:base.boards,mode:base.mode,missing}
 check(Array.isArray(book.vendors)&&book.vendors.length===2,'需要两家渠道。')
 const [a,b]=book.vendors
 for(const v of book.vendors){
  check([v.seller,v.delivery,v.evidence].every(t=>typeof t==='string'&&!!t.trim()&&t.trim()===t&&t.length<=240),'请填写渠道、交付条件和凭证编号。')
  check(v.taxIncluded===true&&typeof v.date==='string'&&/^20\d\d-\d\d-\d\d$/.test(v.date)&&
   Number.isFinite(Date.parse(v.date))&&new Date(v.date).toISOString().slice(0,10)===v.date,'需要有效日期及含税报价。')
  check(Array.isArray(v.prices)&&v.prices.length===base.groups.length,'报价行数与物料组不一致。')
 }
 check(a.date===b.date&&a.delivery===b.delivery&&a.seller.toLowerCase()!==b.seller.toLowerCase(),'须为不同渠道、同日、同交付条件。')
 const freight=book.vendors.map(v=>money(v.freight))
 let states=new Map<number,Path>([[0,{cost:0,picks:[]}]])
 const unavailable:string[]=[]
 base.groups.forEach((g,index)=>{
  const next=new Map<number,Path>()
  let options=0
  book.vendors.forEach((v,i)=>{
   const p=v.prices[index]
   check(p?.refs===g.refs.join(',')&&qty(p.moq)&&qty(p.pack)&&qty(p.stock,0)&&qty(p.from)&&qty(p.to)&&p.from<=p.to,'请核对起订量、包装、库存及单价适用区间。')
   const amountPer=money(p.unit,true),fee=money(p.fee)
   const buy=Math.ceil(Math.max(g.required,p.moq,p.from)/p.pack)*p.pack
   if(buy>p.stock||buy>p.to)return
   options++
   const amount=amountPer*buy+fee
   for(const [mask,path] of states){
    const used=mask|(1<<i)
    const cost=path.cost+amount+(used===mask?0:freight[i])
    check(Number.isSafeInteger(cost),'合计超出精度范围。')
    if(cost<(next.get(used)?.cost??Infinity))next.set(used,{cost,picks:[...path.picks,{index,channel:i?'B':'A',buy,amount}]})
   }
  })
  if(!options)unavailable.push(...g.refs)
  states=next
 })
 if(unavailable.length||(base.mode!=='DEMO'&&unresolved.length))
  return {...context,status:'INCOMPLETE' as const,unavailable}
 const single=Math.min(states.get(1)?.cost??Infinity,states.get(2)?.cost??Infinity)
 const [mask,best]=[...states].sort(([i,x],[j,y])=>x.cost-y.cost||i-j)[0]
 return {...context,status:book.mode==='DEMO'?'SIMULATION_ONLY' as const:'PENDING_REVIEW' as const,
  channelA:states.get(1)?.cost??null,channelB:states.get(2)?.cost??null,mask,total:best.cost,
  freight:(mask&1?freight[0]:0)+(mask&2?freight[1]:0),picks:best.picks,
  difference:Number.isFinite(single)?single-best.cost:null}
}
