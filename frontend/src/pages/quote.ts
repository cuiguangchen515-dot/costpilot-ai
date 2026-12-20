export type Item = { supplier:string; mpn:string; value:string; quantity:number; refs:string[] }
export type Prices = Record<string,[string,string]>
export type Metric = { wireLength:number; pathTurns:number; minPartGap:number; titleClearance:number; lengthScore:number }
export type Screening = { capturedAt:string; matched:{supplier:string;category:string; candidates:{
  supplier:string; category:string; status:'BLOCKED'|'REVIEW_ONLY'; reasons:string[]
}[]}[] }
export type Summary = { screening:Screening; bom:Item[]; layoutComparison:{compact:Metric;wide:Metric}[] }

// RMB in 1/10000 yuan. At most 56 placements, 9999 sets and 99999.9999 per item.
function unit(text:string) {
  const s=text.trim()
  if(!s)return null
  if(!/^\d{1,5}(?:\.\d{1,4})?$/.test(s))throw Error('单价请输入 0 至 99999.9999，最多四位小数')
  const [whole,fraction='']=s.split('.')
  return Number(whole)*10000+Number(fraction.padEnd(4,'0'))
}
export function yuan(n:number|null) {
  if(n===null)return ''
  return Math.floor(n/10000)+'.'+String(n%10000).padStart(4,'0').replace(/0+$/, '').padEnd(2,'0')
}
type Terms={min?:string;pack?:string;fee?:string}
export type Rules = Record<string,Partial<Record<'A'|'B',Terms>>>
function amount(s:string|undefined){
  if(!s)return 1
  if(!/^[1-9]\d{0,4}$/.test(s))throw Error('起订量和包装倍数限 1 至 99999 的整数')
  return Number(s)
}
function offer(need:number,price:number|null,terms:Terms={}){
  const min=amount(terms.min),pack=amount(terms.pack),fee=unit(terms.fee??'')??0
  const buy=Math.ceil(Math.max(need,min)/pack)*pack
  const total=price===null?null:buy*price+fee
  if(total!==null&&!Number.isSafeInteger(total))throw Error('金额超过计算范围')
  return {min,pack,fee,buy,total}
}
export function calculate(items:Item[], prices:Prices, count:string,rules:Rules={}){
  if(!/^[1-9]\d{0,3}$/.test(count))throw Error('套数请输入 1 至 9999 的整数')
  let extra=0,known=0,missing=0,qty=0,paired=0,saved=0
  const rows=items.map(item=>{
    const [left,right]=prices[item.supplier]??['','']
    let a,b
    try{a=unit(left);b=unit(right)}catch(e){throw Error(item.supplier+'　'+(e as Error).message)}
    const quantity=item.quantity*Number(count)
    let A,B
    try{
      A=offer(quantity,a,rules[item.supplier]?.A)
      B=offer(quantity,b,rules[item.supplier]?.B)
    }catch(e){throw Error(item.supplier+'　'+(e as Error).message)}
    const tie=A.total!==null&&A.total===B.total
    const win=A.total===null?B:B.total===null?A:
      (tie?A.buy<=B.buy:A.total<B.total)?A:B
    const cost=win.total
    const source=cost===null?'缺价':tie&&A.buy===B.buy?'同价':win===A?'A':'B'
    const buy=cost===null?null:win.buy
    if(buy!==null)extra+=buy-quantity
    qty+=quantity
    if(cost===null)missing++
    else known+=cost
    if(A.total!==null&&B.total!==null){paired++;saved+=Math.max(0,A.total-B.total)}
    return {...item,quantity,a,b,source,cost,buy,A,B}
  })
  if(!Number.isSafeInteger(known)||!Number.isSafeInteger(saved))throw Error('金额超过计算范围')
  return {rows,known,missing,qty,paired,saved,extra}
}
export function toCsv(result:ReturnType<typeof calculate>){
  const table=[['订货号','型号','标称值','单套位号','批量数量','A 单价/元','B 单价/元','采用报价','已报价金额/元','选用采购量','选用余量',
    ...['A','B'].flatMap(k=>['起订量','包装倍数','固定费/元','采购量','合计/元'].map(label=>k+' '+label))],
    ...result.rows.map(r=>[r.supplier,r.mpn,r.value,r.refs.join(' '),r.quantity,yuan(r.a),yuan(r.b),r.source,yuan(r.cost),r.buy??'',r.buy===null?'':r.buy-r.quantity,
      ...[r.A,r.B].flatMap(q=>[q.min,q.pack,yuan(q.fee),q.total===null?'':q.buy,yuan(q.total)])])]
  return '\uFEFF'+table.map(row=>row.map(v=>{
    const s=String(v).replace(/^([=+@-])/,"'$1")
    return '"'+s.replace(/"/g,'""')+'"'
  }).join(',')).join('\r\n')
}
