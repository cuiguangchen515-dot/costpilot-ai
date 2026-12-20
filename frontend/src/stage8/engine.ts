import boardLayers from './layerCounts.json'
import {calculate, yuan, type Prices,type Rules,type Item} from '../pages/quote'
import data from './cases.json'
import type {Board,Part,Layout} from '../pcb/model'
export const tiers=['direct','standard','guard'] as const
export type Tier=typeof tiers[number]
export const names={RC:'RC 低通',LDO:'LDO 稳压',TIMER:'555 振荡器',AMP:'同相运放',LED:'LED 限流',MCU:'MCU 最小系统'}
export type Kind=keyof typeof names
export const title={direct:'低成本',standard:'均衡',guard:'保护增强'}
export type Fitted=Part & {value:string;dnp?:boolean}
export type Case={case:Kind;tier:Tier;file:string;sha:string;assembly:number;
 board:Omit<Board,'parts'>&{parts:Fitted[];metrics:{metric:string;result:number;unit:string}}
 stats:{drc:number;unconnected:number;mm:number;vias:number;nets:number;pins:number};erc:number;parity:number;
 simulation:{scope:string;measured:number;unit:string};positions:Layout;labels:Record<string,number[]>;
 traces:{points:number[][];net:string;layer:number;width:number}[];vias:{at:number[];net:string}[];
 pads:Record<string,{rect:{x1:number;x2:number;y1:number;y2:number};net:string}>}
export const cases=data as unknown as Case[]
export const essentials:Record<Kind,string>={
 RC:'保留 R1、C1 以维持滤波极点。检查输入幅度和源阻抗。',
 LDO:'保留输入和输出电容，核对稳压器稳定性与电容直流偏压。',
 TIMER:'保留定时、控制端和电源去耦网络。5 V 名义电压已到所选 TVS 的工作上限，须复核正偏差。',
 AMP:'保留两只反馈电阻及去耦。入口防护只覆盖 VCC，信号 IN 仍须单独复核。',
 LED:'限流电阻 R1 必须保留。正向压降与温升仍会影响电流。',
 MCU:'保留复位上拉、去耦和全部 ISP 节点。VCC 上的保护不覆盖数字引脚。'}
export type Inputs={priceDate?:string;count:string;budget:string;limit:string;wire:boolean;tv:boolean;objective:'balanced'|'price'|'area'|'guard';
 prices:Prices;rules:Rules;demo:boolean;includeExtras:boolean;fees:Partial<Record<Tier,string>>}
export const defaults=():Inputs=>({count:'10',budget:'',limit:'',wire:false,tv:false,objective:'balanced',prices:{},rules:{},demo:false,includeExtras:false,fees:{}})
export const priceKey=(p:Fitted)=>p.supplier==='UNBOUND'?'待绑定/'+p.footprint+'/'+p.mpn:p.supplier
export function items(parts:Fitted[]){
 const groups=new Map<string,Item>()
 for(const p of parts.filter(p=>!p.dnp)){
  const supplier=priceKey(p)
  const item=groups.get(supplier)??{supplier,mpn:p.mpn,value:p.value,quantity:0,refs:[]}
  if(item.mpn!==p.mpn||item.value!==p.value||item.refs.includes(p.ref))throw Error('料号冲突 '+supplier)
  item.refs.push(p.ref);item.quantity++;groups.set(supplier,item)
 }
 return Array.from(groups.values())
}
export const currency=(num:number|null)=>num===null?'待核价':'¥'+yuan(num)
export function demoOffers(parts:Fitted[]){
 const prices:Prices={},rules:Rules={}
 for(const p of parts){
  const k=priceKey(p)
  const a=p.ref==='TVS1'?0.36:p.ref.startsWith('J') ? .45:p.ref.startsWith('U')?2.2:p.ref==='D1' ? .14:.06
  prices[k]=[a.toFixed(2),(a*.8).toFixed(3)]
  rules[k]={B:{min:'20',pack:'10',fee:'0.50'}}
 }
 return {prices,rules,demo:true}
}
function money(text:string){
 if(!text.trim())return null
 if(!/^\d{1,8}(\.\d{1,4})?$/.test(text.trim()))throw Error('金额限 8 位整数和至多 4 位小数')
 const [i,f='']=text.trim().split('.')
 return Number(i)*10000+Number(f.padEnd(4,'0'))
}
// The existing 18 review designs are rectangular, two-layer boards.
// Same family alone does not establish the same connector or protection requirement.
export function comparisonScope(group:Case[]){
 const outline=new Set(group.map(x=>JSON.stringify([x.board.width,x.board.height])))
 const layers=new Set(group.map(x=>(boardLayers as Record<string,number|undefined>)[x.file]))
 const sameOutline=group.length===3 && outline.size===1
 const sameLayers=group.length===3 && layers.size===1 && !layers.has(undefined)
 return {sameOutline,sameLayers,functionEquivalence:'UNVERIFIED',classification:'DESIGN_DIFFERENCES',
  optimizationEligible:false,allowPurchase:false,amountType:'ESTIMATE',priceValidity:'UNVERIFIED'}
}
export function compare(kind:Kind,q:Inputs){
 const budget=money(q.budget)
 if(q.limit&&(!/^\d{1,5}(\.\d{1,2})?$/.test(q.limit)||Number(q.limit)<=0))throw Error('面积上限须为正数，最多两位小数')
 const group=cases.filter(c=>c.case===kind)
 if(group.length!==3||tiers.some(t=>group.filter(c=>c.tier===t).length!==1))throw Error('候选工程集不完整')
 const rows=group.map(c=>{
  const b=c.board, t=c.tier, connector=t!=='direct',clamp=t==='guard',area=b.width*b.height
  const block:string[]=[]
  const quote=calculate(items(b.parts),q.prices,q.count,q.rules)
  const fee=q.includeExtras?money(q.fees[t]??''):0
  const cost=quote.missing||fee===null?null:quote.known+fee
  if(cost!==null&&!Number.isSafeInteger(cost))throw Error('报价超出计算范围')
  if([c.erc,c.stats.drc,c.stats.unconnected,c.parity].some(v=>v!==0))block.push('工程检查未通过')
  if(c.assembly*Number(q.count)!==quote.qty)block.push('装配数不符')
  if(!q.wire&&!connector)block.push('未允许直焊')
  if(q.tv&&!clamp)block.push('缺少入口 TVS')
  if(q.limit&&area>Number(q.limit))block.push('超出面积')
  if(budget!==null&&(cost===null||cost>budget))block.push(cost===null?'预算缺价':'超出预算')
  const removed=b.parts.filter(p=>p.dnp).map(p=>p.ref)
  const line=c.pads['J1.1'].net
  const note=t==='direct'?'不装 '+removed.join('、')+'，保留焊盘。需另计焊线人工、应力释放和接线复核。':t==='guard'?'TVS1 接在 '+line+' 和 GND 之间。仅为候选防护，需复核钳位、电容和泄放路径。':'保留全部连接器和原功能元件。未加入口 TVS，外部环境风险需复核。'
  return {c,t,connector,clamp,area,line,note,removed,block,fee,cost,quote,front:false}
 })
 const feasible=rows.filter(r=>!r.block.length)
 const fullyPriced=feasible.length>0&&feasible.every(r=>r.cost!==null)&&!rows.some(r=>r.block.length===1&&r.block[0]==='预算缺价')
 const scope=comparisonScope(group)
 // Choices may differ in assembly, outline and protection. No cross-design ranking.
 return {rows,fullyPriced,winner:null as Tier|null,feasible:feasible.length,scope}
}
export function decision(kind:Kind,q:Inputs,selected:Tier){
 const x=compare(kind,q),row=x.rows.find(r=>r.t===selected)!
 return {version:'S8.1-review2',kind,selected,recommendation:x.winner,comparison:x.scope,
  priceAsOf:q.demo?'UNKNOWN':q.priceDate||'UNKNOWN',notice:'方案差异，金额仅为估算，禁止据此下单',
  status:row.block.length?'BLOCKED':row.cost===null?'QUOTE_INCOMPLETE':'REVIEW_ONLY',
  priceSource:q.demo?'DEMO_OR_MIXED':Object.keys(q.prices).length?'USER_INPUT':'NONE',moneyUnit:'CNY_0.0001',inputs:q,
  scope:q.includeExtras?'BOM_PLUS_BATCH_EXTRAS':'BOM_ONLY',release:false,nativeDRC:'NOT_RUN',esdTest:'NOT_RUN',
  constraints:essentials[kind],alternatives:x.rows.map(({c,...r})=>({...r,file:c.file,sha256:c.sha,stats:c.stats,assembly:c.assembly,simulation:c.simulation}))}
}
