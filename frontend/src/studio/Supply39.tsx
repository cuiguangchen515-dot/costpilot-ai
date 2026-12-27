import {useState} from 'react'
import './supply39.css'
import {OriginPanel,policyLabels,regionName,uncovered,type Policy,type Census,type Identity} from './Origin39'

type Choice=Identity & {code:string,brand:string,model:string,stockSnapshot:number,tiers:number[][],url:string,lookupDate:string,approxCacheAge:string,moq:number,multiple:number}
type Group={rating:string,refs:string[],current:string,choices:Choice[]}
type Change={refs:string[],old:string,new:string}
type Line={refs:string[],stock?:number,need:number,orderQty?:number,unit?:number,subtotal:number|null,reason?:string}
type Total={lines:Record<string,Line>,missing:Record<string,string>,pricedSubtotal:number|null}
type Candidate={origin?:Census,eligible?:boolean,minResistorVoltage?:number,stockFloor?:number,changes:Change[],total:Total,delta:number|null}
type Vendor={book:{vendor:string,date:string|null,terms:string},baseline:Total,winner:Candidate|null,candidates:Candidate[],eligible:number,decision:string}
type Report={mode?:Policy,currency:string,source:string,boards:number,openedSHA256:string,books:Vendor[],ranking:string[],fullBOM:boolean}
type Receipt={mode?:Policy,originBefore?:Census,originAfter?:Census,currentSHA256:string,previousSHA256:string,referenceDelta:number,changes:Change[],currency:string,boards:number,vendor:string,current:Total,baseline:Total}
export type SupplyProject={origin?:Census,selectionParts?:Group[],archive:string,file:string,sha256:string,library37:Group[],supplyTemplates:{csv:string,json:object},receipt39?:Receipt}
export type Input39={name:string,text:string,format:'csv'|'json'}
type Props={mode?:Policy,select?:(value:Policy)=>void,p:SupplyProject,lot:string,inputs:Input39[],setInputs:(x:Input39[])=>void,locked:boolean,
 api:(body:object,path?:string)=>Promise<any>,save:(name:string,data:Blob)=>void,apply:(obj:any)=>void,wait:(v:boolean)=>void}
const money=(n?:number|null)=>n==null?'—':(n/10000).toFixed(4)
const changes=(items:Change[])=>items.map(x=>x.refs.join(' / ')+'　'+x.old+' → '+x.new).join('；')||'保留原料号'
const labels:Record<string,string>={MISSING_PRICE:'缺价',UNBOUND:'未绑定',STOCK_SHORT:'库存不足'}
const errors:Record<string,string>={SUPPLY_BOOK:'报价无效。请核对型号、库存、起订量、凭证及各表日期、含税条款和接插件范围。',PRICE_DRIFT:'方案已变化，请重新比较。',COMPARISON_BLOCKED:'工程或报价复核失败，未修改工程。'}
function Breakdown({total}:{total:Total}){
 return <div className="rv-scroll"><table><thead><tr><th>料号与位号</th><th>需求 / 计价</th><th>库存快照</th><th>单价</th><th>小计</th></tr></thead>
 <tbody>{Object.entries(total.lines).map(([k,l])=><tr key={k}><td>{k}<small>{l.refs.join(' ')}</small></td><td>{l.need} / {l.orderQty??'—'}</td><td>{l.stock??'—'}</td><td>{money(l.unit)}</td><td>{l.reason?labels[l.reason]:money(l.subtotal)}</td></tr>)}</tbody></table></div>
}

export function Supply39({mode,select,p,lot,inputs,setInputs,locked,api,save,apply,wait}:Props){
 const [state,setState]=useState<{report:Report,ticket:string}>(),[err,error]=useState('')
 const r=state?.report,receipt=p.receipt39
 const groups=mode&&p.selectionParts?p.selectionParts:p.library37
 const bound=!!p.origin?.byCode.C5160785
 const valid=/^[1-9]\d{0,3}$|^10000$/.test(lot)
 const json=(name:string,data:object)=>save(name,new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
 async function run(job:()=>Promise<void>){
  wait(true);error('')
  try{await job()}catch(e){setState(undefined);const msg=(e as Error).message;error(errors[msg]||msg)}finally{wait(false)}
 }
 async function load(files:File[]){
  setState(undefined);setInputs([])
  if(files.length>4||files.some(f=>f.size>48000||!/[.](csv|json)$/i.test(f.name)))throw Error('最多选择四张 CSV 或 JSON 表，每张不超过 48 KB。')
  const next:Input39[]=[]
  for(const f of files)next.push({name:f.name,text:await f.text(),format:/[.]csv$/i.test(f.name)?'csv':'json'})
  setInputs(next)
 }
 async function request(vendor?:string){
  const body={op:'source39',...(mode?{mode}:{}),archive:p.archive,count:Number(lot),files:inputs.map(({format,text})=>({format,text}))}
  if(vendor===undefined){
   setState(undefined)
   const obj=await api(body,'/api/studio/reopen')
   if((mode&&obj.report.mode!==mode)||obj.report.openedSHA256!==p.sha256||obj.report.boards!==Number(lot))throw Error('PRICE_DRIFT')
   setState(obj)
  }else{
   const obj=await api({...body,confirm:state?.ticket,vendor},'/api/studio/reopen')
   if((mode&&obj.receipt.mode!==mode)||obj.receipt.previousSHA256!==p.sha256||obj.receipt.currentSHA256!==obj.project.sha256)throw Error('PRICE_DRIFT')
   apply({...obj.project,receipt39:obj.receipt})
  }
 }
 return <section className="b30-panel supply39" aria-label="多器件比价">
 <div className="s39-head"><div><small>器件库与供应商报价</small><h3>多器件比价</h3></div><b>{valid?lot+' 套':'请检查板数'}</b></div>
 {mode&&select&&p.origin&&<OriginPanel summary={p.origin} mode={mode}
 select={value=>{setState(undefined);error('');select(value)}} download={()=>json('S39_'+p.file+'_origin.json',{file:p.file,sha256:p.sha256,scope:'BRAND_BY_REFERENCE',origin:p.origin,release:false})}/>}
 {receipt&&<div className="s39-result"><b>已应用换料 · {receipt.vendor} · {receipt.boards} 套</b>
 {receipt.mode&&<p>{policyLabels[receipt.mode]} · 大陆品牌位号占比 {receipt.originBefore?.percent}% → {receipt.originAfter?.percent}%</p>}
 <p>{changes(receipt.changes)}</p><p>确认时已计价小计 {money(receipt.baseline.pricedSubtotal)} → {money(receipt.current.pricedSubtotal)} {receipt.currency}。新工程请按当前验收状态复核。</p>
 <button onClick={()=>json('S39_'+p.file+'_receipt.json',receipt)}>导出换料记录</button></div>}
 <details><summary>本板器件库 · {groups.reduce((n,g)=>n+g.choices.length,0)} 个在用或候选料号</summary>
 <div className="rv-scroll"><table><thead><tr><th>规格 / 位号</th><th>立创料号 / 型号</th><th>起订 / 倍数</th><th>库存快照</th><th>阶梯单价 USD</th></tr></thead>
 <tbody>{groups.flatMap(g=>g.choices.map(o=><tr key={o.code}><td>{g.rating}<small>{g.refs.join(' ')}</small></td>
 <td><a href={o.url} target="_blank" rel="noreferrer">{o.code} ↗</a> {g.current===o.code?'在用':'候选'}<small>{o.brand} · {o.model}</small>{o.region&&<small>{regionName(o.region)} {o.resistorVoltage?o.resistorVoltage+' V':''}</small>}</td>
 <td>{o.moq} / {o.multiple}</td><td>{o.stockSnapshot}<small>{o.lookupDate} 查阅</small></td>
 <td><details><summary>{money(o.tiers[0][1])} 起订价</summary>{o.tiers.map(([t,u])=><small key={t}>{t}+　{money(u)}</small>)}</details></td></tr>))}</tbody></table></div></details>
 <p>按上方板数比较 10 kΩ、270 Ω 和 10 nF 的可用组合。每次只使用一家供应商的整张表。{bound?"接插件固定为 C5160785，缺价或库存不足时停止推荐。":"接插件报价只用于试算，不回写工程。"}多表导入须为同日、同条款的人民币含税报价。</p>
 <div className="b30-bar">
 <button onClick={()=>save('S39_'+p.file+'.csv',new Blob(['\ufeff',p.supplyTemplates.csv],{type:'text/csv;charset=utf-8'}))}>下载 CSV 模板</button>
 <button onClick={()=>json('S39_'+p.file+'.json',p.supplyTemplates.json)}>下载含接插件模板</button>
 {!locked&&<label className="b30-file">导入 1–4 张报价表<input aria-label="供应商报价" type="file" multiple accept=".csv,.json" onChange={e=>{
 const files=Array.from(e.target.files||[]);e.target.value='';if(files.length)run(()=>load(files))
 }}/></label>}</div>
 <p>{inputs.length?'使用本地报价 · '+inputs.map(x=>x.name).join('、'):'使用 LCSC 美元公开快照，非实时库存。'}{locked?' 请先移除上方单表，再切换到多表。':''}</p>
 {inputs.some(x=>x.name.startsWith('TEST_'))&&<p>测试数据，仅用于验证计算。</p>}
 <div className="b30-bar"><button className="cp-primary" disabled={!valid} onClick={()=>run(()=>request())}>计算组合与预览</button>
 {!locked&&inputs.length>0&&<button onClick={()=>{setState(undefined);setInputs([]);error('')}}>清除供应商表</button>}
 {r&&<button onClick={()=>json('S39_'+p.file+'_comparison.json',r)}>导出比价明细</button>}</div>
 {err&&<p role="alert" className="rv-quote-error">{err}</p>}
 {r&&<><p>{r.fullBOM?bound?'全部位号已计价，含德艺隆接插件。':'含接插件的条件 BOM，凭证由用户提供。':'仅比较覆盖一致的已计价物料。'}不含 PCB、贴装和物流，整板报价 INCOMPLETE。{r.source==='LCSC_PUBLIC_CACHE'?'公开快照日期不一，税费未核实。':'本地报价未独立核实。'}</p>
 {r.ranking.length>1&&<p>各家按当前策略排序　{r.ranking.join(' → ')}</p>}
 {r.books.map(v=><article key={v.book.vendor} className="s39-result"><div className="s39-head"><b>{v.book.vendor}　{v.book.date||'公开快照'}</b><span>可比 {v.eligible} / {v.candidates.length} 组</span></div>
 {v.book.date&&<p>{v.book.terms}</p>}
 {v.decision!=='ORIGIN_BLOCKED'&&<div className="s39-amount"><small>{bound&&v.winner?'全部元件合计':'已计价小计'}　</small>{money(v.baseline.pricedSubtotal)} → {money(v.winner?.total.pricedSubtotal)} {r.currency}</div>}
 {v.winner?.origin&&<><p>方案大陆品牌位号占比　<b>{v.winner.origin.percent.toFixed(2)}%</b>　{v.winner.origin.mainland} / {v.winner.origin.total}</p>
 {uncovered(v.winner.origin)&&<p>非大陆品牌及待核实位号　{uncovered(v.winner.origin)}</p>}
 <p>电阻最低额定电压 {v.winner.minResistorVoltage} V · 已计价物料中最少可覆盖 {v.winner.stockFloor} 批</p>
 {v.winner.minResistorVoltage===50&&<p className="o39-note">方案含 50 V 额定电阻，低于另一些候选的 75 V。请核对额定参数后再确认。</p>}</>}
 {v.decision==='PREVIEW'&&v.winner?<><p>参考小计{(v.winner.delta??0)>0?'增加':v.winner.delta===0?'不变，差额':'减少'} {money(Math.abs(v.winner.delta??0))} {r.currency}，请复核器件规格与适配性。</p>
 <p>{changes(v.winner.changes)}</p>
 <button className="cp-primary" onClick={()=>run(()=>request(v.book.vendor))}>确认应用此方案</button></>:<p>{v.decision==='ORIGIN_BLOCKED'?'未找到覆盖所有位号的纯国产方案，已停止推荐。':v.decision==='NO_STOCK_OR_PRICE'?'纯国产组合或基准缺价、库存不足，停止推荐。':v.decision==='BASELINE_GAP'?'基准缺价或库存不足，暂停推荐。':v.decision==='LIMITED'?'部分方案缺价或库存不足，可比方案中保留现版。':mode&&mode!=='cost'?'按当前策略保留现版。':'现版已是最低小计，保留现版。'}</p>}
 <details><summary>核对当前 BOM 和库存</summary><Breakdown total={v.baseline}/></details>
 <details><summary>查看组合明细</summary>{v.candidates.map((c,i)=><details key={i}><summary>{c.eligible===false||c.delta===null?'不可比':money(c.total.pricedSubtotal)+' '+r.currency}　{changes(c.changes)}</summary><Breakdown total={c.total}/></details>)}</details>
 </article>)}</>}
 </section>
}
