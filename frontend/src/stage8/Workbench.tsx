import {useState} from 'react'
import {cases,defaults,compare,currency,decision,demoOffers,essentials,items,names,title,tiers,type Inputs,type Tier,type Kind} from './engine'
import {toCsv} from '../pages/quote'
import {Circuit} from '../pages/BoardCanvas'
import bundles from './bundles.json'
import '../pages/pcb.css'
import './stage8.css'
type Draft={q:Inputs;selected:Tier}
const cache=new Map<Kind,Draft>()
let recent:Kind='LDO'
const start=(kind:Kind):Draft=>cache.get(kind)??{q:defaults(),selected:'standard'}
function download(name:string,body:BlobPart,type:string){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([body],{type}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
const msg=(err:unknown)=>err instanceof Error?err.message:'输入无效'
export function Workbench({pricing=false}:{pricing?:boolean}){
 const [kind,setKind]=useState(recent),[draft,show]=useState(()=>start(recent))
 const [focus,mark]=useState(''),[notice,tell]=useState(''),[editing,edit]=useState(pricing)
 const {q,selected}=draft
 function update(delta:Partial<Inputs>,pick=selected){
  const next={selected:pick,q:{...q,...delta}};cache.set(kind,next);show(next);tell('')
  if(pick!==selected)mark('')
 }
 function choose(k:Kind){recent=k;setKind(k);show(start(k));mark('');tell('')}
 const union=cases.find(c=>c.case===kind&&c.tier==='guard')!.board.parts
 const list=items(union)
 const active=cases.find(c=>c.case===kind&&c.tier===selected)!
 let result:ReturnType<typeof compare>|undefined,error=''
 try{result=compare(kind,q)}catch(e){error=msg(e)}
 const r=result?.rows.find(e=>e.t===selected)
 const source=q.demo?'示例或混合价':Object.keys(q.prices).length?'用户录入':'未提供价格'
 const date=q.demo?'未知':q.priceDate||'未知'
 const disclaimer='方案差异 · 金额仅供估算 · 禁止据此下单'
 const csvHeader='\uFEFF"'+disclaimer+'","来源 '+source+'","价格日期 '+date+'","时效未核验"\r\n'
 const form=(label:string,value:string,onChange:(v:string)=>void,placeholder='可选')=><label>{label}<input aria-label={label} value={value} inputMode="decimal" onChange={e=>onChange(e.target.value)} placeholder={placeholder}/></label>
 function price(id:string,idx:0|1){
  const key=idx?'B':'A',t=q.rules[id]?.[key]??{}
  return <div className="s8-offer"><input placeholder="缺价" aria-label={id+' '+key+' 单价'} value={q.prices[id]?.[idx]??''} inputMode="decimal" onChange={e=>{
   const pair:[string,string]=[...(q.prices[id]??['',''])];pair[idx]=e.target.value;update({prices:{...q.prices,[id]:pair}})
  }}/>
  <details><summary>起订 {t.min||1} · 包装 {t.pack||1} · 费用 {t.fee||0}</summary>
   {(['min','pack','fee'] as const).map((k,i)=><label key={k}>{['起订量','包装倍数','单项固定费'][i]}
    <input inputMode="decimal" value={t[k]??''} placeholder={i===2?'0':'1'} onChange={e=>update({rules:{...q.rules,[id]:{...q.rules[id],[key]:{...t,[k]:e.target.value}}}})}/></label>)}
  </details></div>
 }
 const exportName='CP8_'+kind+'_'+selected
 async function getProject(){
  if(!r||r.block.length)return
  try{
   const bytes=Uint8Array.from(atob(bundles[active.file as keyof typeof bundles]),x=>x.charCodeAt(0))
   if(!crypto.subtle)throw Error('此浏览器不支持文件校验。请用本地浏览器或 HTTPS 打开。')
   const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('')
   if(digest!==active.sha)throw Error('工程摘要不一致，已停止导出')
   download(active.file,bytes,'application/zip');tell('已校验并请求下载 '+active.file)
  }catch(e){tell(msg(e))}
 }
 const board=active.board
 const pricingPanel=<section className="s8-prices">
  <div className="s8-line"><h3>物料估算 · 每件人民币</h3>
  <button onClick={()=>update(demoOffers(union))} disabled={!!Object.keys(q.prices).length||!!Object.keys(q.rules).length}>填入示例价</button>
  <button onClick={()=>update({prices:{},rules:{},fees:{},demo:false,priceDate:''})}>清空报价</button>
  <button onClick={()=>edit(false)}>返回比较</button></div>
  <p>{q.demo?'演示数据，手动覆盖后仍按混合示例处理。清空后再录入参考单价。':'录入参考单价。空白代表缺价。'} 同型号按单板用量合并，先计起订量、整包和单项费用，再选择总价较低的一方。报价只保留在当前页面会话中。</p>
  <div className="s8-scroll"><table><thead><tr><th>型号 / 编号</th><th>单板位号</th><th>报价 A</th><th>报价 B</th><th>估算采用</th></tr></thead><tbody>
  {list.map(item=>{
   const id=item.supplier,row=r?.quote.rows.find(v=>v.supplier===id)
   return <tr key={id}><td><b>{item.mpn}</b><br/>{id.startsWith('待绑定')?'供应编号待绑定':id} · {item.value}</td>
   <td>{row?.refs.join(' / ')??'当前不装'}</td><td>{price(id,0)}</td><td>{price(id,1)}</td><td>{row?<>{row.source} · {currency(row.cost)}<br/>{row.buy===null?'':`买 ${row.buy} / 需 ${row.quantity}`}</>:'—'}</td></tr>
  })}</tbody></table></div>
  <div className="s8-line"><label><input type="checkbox" checked={q.includeExtras} onChange={e=>update({includeExtras:e.target.checked})}/> 计入整批板费、装配与线材等附加费</label>
   {q.includeExtras&&tiers.map(t=><div key={t}>{form(title[t]+'附加费',q.fees[t]??'',v=>update({fees:{...q.fees,[t]:v}}),'必填，可为 0')}</div>)}</div>
 </section>
 return <div className="cp456 s8">
  <header><div><small>COSTPILOT　/　08　　设计决策</small><h1>{pricing?'成本估算':'方案差异'}</h1></div>
   <div className="s8-line"><span className={q.demo?'s8-demo':''}>{q.demo?'示例价 · 非采购报价':q.includeExtras?'物料与整批附加费':'仅计物料费'}</span>
   <button onClick={()=>edit(!editing)}>{editing?'查看比较':'编辑报价'}</button></div></header>
  <nav>{(Object.keys(names) as Kind[]).map(k=><button key={k} aria-pressed={kind===k} onClick={()=>choose(k)}>{names[k]}</button>)}</nav>
  <section className="s8-fields">
   {form('板数',q.count,v=>update({count:v}),'1 至 9999')}
   {form('整批预算 / 元',q.budget,v=>update({budget:v}),'不限制')}
   {form('单板面积 / mm²',q.limit,v=>update({limit:v}),'不限制')}
   <label>价格日期<input type="date" max="9999-12-31" disabled={q.demo} value={q.demo?'':q.priceDate||''} onChange={e=>update({priceDate:e.target.value})}/></label>
   <div><label><input type="checkbox" checked={q.wire} onChange={e=>update({wire:e.target.checked})}/> 允许取消插接件，改用直焊</label>
   <label><input type="checkbox" checked={q.tv} onChange={e=>update({tv:e.target.checked})}/> 必须保留入口 TVS</label></div>
  </section>
  {editing&&pricingPanel}
  <div className="s8-line s8-rank">
   <b role="status">{error||(!result?.feasible?'没有满足全部约束的方案':disclaimer)}</b>
   <span>{source} · 价格日期 {date} · 时效未核验 · {result?.fullyPriced?'仅比较设计取舍':'有缺价，不计算节省额'}</span>
  </div>
  <div className="s8-cards">
  {result?.rows.map(a=><button key={a.t} className="s8-card" data-tier={a.t} aria-pressed={selected===a.t} onClick={()=>update({},a.t)}>
   <div className="s8-line"><b>{title[a.t]}</b><span className={a.block.length?'s8-failed':''}>{a.block.length?'受限':'备选'}</span></div>
   <strong>{a.cost===null?'待估算':'估算 '+currency(a.cost)}</strong>
   <div>{a.block.join(' · ')||(a.cost===null?(a.quote.missing?'缺 '+a.quote.missing+' 项单价':'缺整批附加费'):'整批估算金额')}</div>
   <div className="s8-values">{a.c.assembly} 件 / 板　{a.c.board.width} × {a.c.board.height} mm　{a.c.stats.vias} 过孔</div>
  </button>)}
  </div>
  <div className="s8-body">
   <section>
    <div className="s8-line"><h3>{names[kind]} · {title[selected]}</h3><span>双层板　{active.stats.mm.toFixed(1)} mm 铜线</span></div>
    <Circuit row={{...active,board,pinMap:Object.fromEntries(Object.entries(active.pads).map(([id,p])=>[id,p.net]))}} focus={focus} pick={s=>mark(focus===s?'':s)}/>
    <p>{focus?focus+'　'+Object.entries(active.pads).filter(([,p])=>p.net===focus).map(([k])=>k).join(' · '):'选择网络高亮。虚线走线表示底层，虚线器件框表示不装配，未显示铺铜。'}</p>
   </section>
   <aside><small>选定方案　/　{title[selected]}</small>
    <h3>{r?.block.length||error?'当前方案受限':'功能与取舍'}</h3>
    {r?.block.map(s=><b key={s} className="s8-failed">{s}　</b>)}<p>{r?.note}</p>
    <p>{essentials[kind]}</p>
    <div className="s8-grid"><div>装配件<b>{active.assembly} 件</b></div><div>单板面积<b>{board.width*board.height} mm²</b></div><div>未绑定料种<b>{r?.quote.rows.filter(v=>v.supplier.startsWith('待绑定')).length??'—'}</b></div></div>
    <p>标称{board.metrics.metric}　{Number(board.metrics.result.toPrecision(5))} {board.metrics.unit}<br/>KiCad ERC / DRC / 未连接　0 / 0 / 0</p>
    {r&&<p>已有单价的物料估算　{currency(r.quote.known)}<br/>整批估算　{currency(r.cost)}　估算余量 {r.quote.extra} 件</p>}
    <div className="s8-actions"><button disabled={!r||!!r.block.length} onClick={getProject}>下载 KiCad 工程 ZIP</button>
    <button disabled={!r||!!r.block.length} onClick={()=>r&&download(exportName+(q.demo?'_DEMO':'')+'_BOM.csv',csvHeader+toCsv(r.quote).slice(1),'text/csv;charset=utf-8')}>物料估算 CSV</button>
    <button disabled={!r} onClick={()=>download(exportName+'.json',JSON.stringify(decision(kind,q,selected),null,2),'application/json')}>决策 JSON</button></div>
    {notice&&<p role="alert">{notice}</p>}
    <p>已选方案导出对应的预生成工程。缺价允许离线审阅，不得用于下单。附加费见决策 JSON。</p>
    <details><summary>工程校验码</summary><code>{active.sha}</code></details>
   </aside>
  </div>
  <section className="s8-notes"><h3>比较依据与验证边界</h3>
  <p>三档的板框、装配或保护范围不同，只展示方案差异。所有金额仅为估算，价格时效未核验，不得据此下单。预算按当前费用口径计算。</p>
  <p>增强档只为 J1 第 1 脚增加一只双向保护器件。<a href="https://assets.nexperia.com/documents/data-sheet/PESD5V0S1BA.pdf" target="_blank" rel="noreferrer">PESD5V0S1BA 数据手册</a>给出的反向工作电压为 5 V。需核对钳位电压与被保护引脚极限。此处未验证整板抗静电、反接、过流、浪涌或温升。仿真沿用标称局部模型，不含 TVS 脉冲及寄生参数。嘉立创原生复测、物料绑定和实物性能均未完成。禁止投产。</p></section>
 </div>
}
