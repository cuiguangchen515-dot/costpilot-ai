import {Budget45,type Proof45} from './Budget45'
import {Header42,type Change42} from './Header42'
import {useState} from 'react'
import {Channel57} from './Compare57'
import {Native54,type EditReceipt} from './Native54'
import {Board,type Geometry} from './Board'
import {Sheet,type Drawing} from './Sheet18'
import './mixed33.css'
import type {Policy} from './Origin39'
import {Supply39,type Input39,type SupplyProject} from './Supply39'
import {Native36,OptionPanel,type Review,type Option36} from './Review36'
type Spec={lanes:string,family:string}
type Preview={ticket:string,spec:Spec,provider:string,parts:number}
type Project=Review & SupplyProject & {edit54?:EditReceipt,proof45?:Proof45,headerReceipt?:Change42,file:string,sha256:string,archive:string,spec:Spec,height:number,geometry:Geometry,diagram:Drawing,
 rows:{ref:string,value:string,model:string,supplier:string}[],counts:Record<string,number>}
type Line={refs:string[],model:string|null,need:number,orderQty?:number,unit?:number,subtotal:number|null,reason?:string}
type Total={scenarioBOM?:number|null,sha256:string,lines:Record<string,Line>,pricedSubtotal:number|null}
type Quote={option?:Option36,binding?:string,source:string,boards:number,currency:string,current:Total,previous:Total|null,referenceDelta:number|null,
 book:Record<string,{url?:string,approxCacheAge?:string}>,reason:string}
type Props={api:(obj:object,path?:string)=>Promise<any>,save:(name:string,data:Blob)=>void,online:boolean}
const starter='设计3.3V三路混合板，CH1一级低通，CH2二分压，CH3红灯，10k电阻用富捷'
const quad='做3.3V四路混合板，CH1两级低通，CH2红灯，CH3一级低通，CH4二分压，10k电阻用富捷'
const label:Record<string,string>={F:'一级低通 · 1591.549 Hz',T:'两级低通 · 595.620 Hz',V:'二分压 · 0.5 × 输入',L:'红灯 · 阳极测点'}
const family:Record<string,string>={Y:'国巨 C98220',U:'厚声 C25804',H:'风华高科 C115324',F:'富捷 C2906982'}
const reasons:Record<string,string>={MODEL_MISMATCH:'模型改动与原文不符，已拒绝。',MODEL_RESPONSE:'模型请求或解析失败，未生成工程。',LIVE_DISABLED:'未启用联网。',NEED_SPEC:'请明确 3.3V、路数、每路功能及 10k 电阻品牌。',DUPLICATE_OR_RANGE:'通道重复或越界。',UNSUPPORTED_TEXT:'未识别指令，请按示例填写，不会忽略多余条件。',NO_CHANGE:'修改前后完全相同。',FAMILY:'请保留至少一路低通或分压。',BAD_QUOTE:'报价表无效或未填写，未生成报价。请核对含税条件、日期、型号、位号和凭证，或移除模板后重新核价。',COMPARISON_BLOCKED:'两份工程无法安全比较。',UNSUPPORTED_IMPORT:'仅支持本模块原样导出的 CP33、CP39 或 CP42 工程。',STALE:'请重新预览。'}
const money=(n?:number|null)=>n==null?'—':(n/10000).toFixed(4)
const lanes=(s:Spec,prev?:Spec)=><div className="mx-lanes">{[...s.lanes].map((v,i)=><div key={i} className={prev&&v!==prev.lanes[i]?'mx-change':''}><strong>CH{i+1}</strong>{prev?.lanes[i]&&v!==prev.lanes[i]&&<del>{label[prev.lanes[i]]}</del>}{label[v]}</div>)}<div><strong>10 kΩ</strong>{prev&&prev.family!==s.family&&<del>{family[prev.family]}</del>}{family[s.family]}</div></div>

export function Costs33({q}:{q:Quote}){
 const pub=q.source==='LCSC_PUBLIC_CACHE',a=q.previous,b=q.current
 const keys=[...new Set([...Object.keys(a?.lines||{}),...Object.keys(b.lines)])]
 return <div><h3>{pub?'LCSC 公开参考价':'用户含税报价 · 未独立核验'}　{q.boards} 套 / {q.currency}</h3>
 <p>已计价物料小计　{a&&money(a.pricedSubtotal)+' → '}<b>{money(b.pricedSubtotal)}</b>　{q.referenceDelta!==null?'同电路参考差额 '+money(q.referenceDelta):q.reason==='CIRCUIT_CHANGED'?'电路已变，暂停降本比较':a?'存在缺价或库存不足，暂停比较':'等待修改后对比'}</p>
 {q.binding==='CAD_PROFILE'&&<p>{b.scenarioBOM!=null?'全部位号已计价 · 元件合计 '+money(b.scenarioBOM)+' '+q.currency:'缺价或库存不足，暂无完整元件合计。'}{a&&a.lines.UNBOUND?' 前版接口未绑定，不计算跨封装差额。':''}</p>}
 {q.binding==='USER_SCENARIO_ONLY'&&<p>接插件按用户提供的料号试算，未修改工程。{b.scenarioBOM!=null?'条件 BOM 合计 '+money(b.scenarioBOM)+' CNY。':'仍有缺价或库存不足。'}凭证真实性未独立核实。</p>}
 <div className="rv-scroll"><table><thead><tr><th>料号 / 来源</th><th>现版位号</th><th>需求 / 计价量</th><th>单价</th><th>前版小计</th><th>现版小计</th></tr></thead><tbody>
 {keys.map(k=>{const l=b.lines[k],old=a?.lines[k],src=pub?q.book[k]:undefined
 return <tr key={k}><td>{src?.url?<a target="_blank" rel="noreferrer" href={src.url}>{k} ↗</a>:k}<small>{l?.model||old?.model}</small></td>
 <td>{l?.refs.join(' ')||'—'}</td><td>{l?l.need+' / '+(l.orderQty??'—'):'—'}</td><td>{money(l?.unit)}</td>
 <td>{money(old?.subtotal)}</td><td>{l?.reason==='UNBOUND'?'接插件未绑定':l?.reason==='MISSING_PRICE'?'缺价':l?.reason==='STOCK_SHORT'?'库存不足':money(l?.subtotal)}</td></tr>})}</tbody></table></div>
 <p>{pub?'公开快照查阅日期见明细，采集时间不同，税费与实时库存未确认。':'使用同一份输入表，凭证散列只用于追溯。'}整板核价 INCOMPLETE，不含 PCB、贴装和物流。禁止据此采购。</p></div>
}

export function Mixed33({api,save,online}:Props){
 const [history,record]=useState<Project[]>([]),[index,point]=useState(-1),[plan,preview]=useState<Preview>()
 const [text,write]=useState(starter),[live,consent]=useState(false),[busy,wait]=useState(false),[err,warn]=useState('')
 const [book,priceFile]=useState<{name:string,raw:string}>(),[lot,count]=useState('100'),[q,quote]=useState<Quote>()
 const [policy,selectPolicy]=useState<Policy>('cost')
 const [inputs,setInputs]=useState<Input39[]>([])
 const [quoteError,setQuoteError]=useState('')
 const clearQuote=()=>{quote(undefined);setQuoteError('')}
 const p=history[index],old=history[index-1],req=(d:object)=>api({op:'mix33',...d})
 const change=(t:string)=>{write(t);consent(false);preview(undefined);warn('')}
 const go=(i:number)=>{point(i);if(i<0){priceFile(undefined);setInputs([])}change(i<0?starter:'');clearQuote()}
 const add=(v:Project,clear=false)=>{const h=clear?[v]:[...history.slice(0,index+1),v].slice(-30);if(clear){priceFile(undefined);setInputs([])}record(h);go(h.length-1)}
 async function run(task:()=>Promise<void>,onError=warn){
  wait(true);warn('')
  try{await task()}catch(e){const msg=(e as Error).message;onError(reasons[msg]||msg)}
  finally{wait(false);consent(false)}
 }
 const runPrice=(task:()=>Promise<void>)=>{clearQuote();return run(task,setQuoteError)}
 const examples=p?[p.spec.family==='Y'?'10k电阻改用厚声':'10k电阻改用国巨',p.spec.lanes[0]==='T'?'把CH1改成一级低通':'把CH1改成两级低通',p.spec.lanes[1]==='L'?'CH2改为二分压':'CH2改为红灯']:[starter,quad]
 return <div className="bank30 mx33"><fieldset disabled={busy}>
 {!p&&<section className="cp-intro">
 <div><b>从一块三路混合板开始</b>
 <p>前两路为一级低通，第三路为红灯指示。打开示例，查看原理图、PCB 和 100 套元件参考价。</p>
 <small>也可在下方输入自己的需求。刷新前请导出工程，当前版本只在本页保留。</small></div>
 <button type="button" className="cp-primary" onClick={()=>run(async()=>{
  const board=await req({sample:'FFL'})
  const item=board.project as Project
  const result=await api({op:'review36',archive:item.archive,previous:null,count:100,book:null},'/api/studio/reopen')
  if(result.quote.current.sha256!==item.sha256)throw Error('示例核价与工程不匹配')
  add(item,true);selectPolicy('strict');count('100');quote(result.quote)
 })}>打开三路示例</button>
 </section>}
 <section className="b30-panel">
 <div className="b30-bar"><b>{p?'修改混合板 · V'+(index+1):'3.3 V 混合信号板'}</b>
 {p&&<><button disabled={!old} onClick={()=>go(index-1)}>撤销</button><button disabled={!history[index+1]} onClick={()=>go(index+1)}>重做</button>
 <button onClick={()=>{if(confirm('清空当前版本历史？')){record([]);go(-1)}}}>重新设计</button></>}
 <label className="b30-file">重开 CP33 / CP39 / CP42<input type="file" accept=".epro2" onChange={e=>{
 const f=e.target.files?.[0];e.target.value=''
 if(f&&(!p||confirm('导入成功后替换当前历史？')))run(async()=>{if(f.size>800000)throw Error('文件过大')
 let a='';for(const n of new Uint8Array(await f.arrayBuffer()))a+=String.fromCharCode(n)
 add((await api({op:'mix33_import',archive:btoa(a)},'/api/studio/reopen')).project,true)})}}/></label></div>
 <Native54<Project> key={index+'-'+p?.sha256} p={p} api={api} save={save} wait={wait} apply={(a,b,n)=>{
  const h=[...history.slice(0,index+1),a,b].slice(-30)
  priceFile(undefined);setInputs([]);selectPolicy('strict');count(String(n));record(h);go(h.length-1)
 }}/>
 <p>2–4 路共地，至少保留一路低通或分压。低通每级 10 kΩ + 10 nF，分压用两颗 10 kΩ。红灯串 270 Ω，TAP 为阳极测点。只按空载或高阻输入估算。</p>
 <div className="b30-bar">{examples.map((x,i)=><button key={x} onClick={()=>change(x)}>{p?x:i?'四路示例':'三路示例'}</button>)}</div>
 <textarea aria-label="混合板需求" rows={2} maxLength={240} value={text} placeholder={examples[0]} onChange={e=>change(e.target.value)}/>
 <div className="b30-bar"><button className="cp-primary" disabled={!text.trim()} onClick={()=>run(async()=>{
 preview(undefined);preview(await req({text,before:p?.spec??null,provider:live?'deepseek':'local',consent:live}))
 })}>{busy?'处理中…':'预览变更'}</button>
 {online?<label><input type="checkbox" checked={live} onChange={e=>{preview(undefined);consent(e.target.checked)}}/> 本次发送指令和通道配置给 DeepSeek，可能计费</label>:<small>本地解析 · 未启用 DeepSeek</small>}</div>
 {err&&<p role="alert">{err}</p>}
 {plan&&<div className="b30-plan"><b>{plan.provider==='deepseek'?'DeepSeek 已核对':'本地解析'} · {plan.parts} 件</b>{lanes(plan.spec,p?.spec)}
 <button className="cp-primary" onClick={()=>run(async()=>{const response=await req({ticket:plan.ticket});add(response.project)})}>确认生成原理图和 PCB</button></div>}</section>
 {p&&<><section className="b30-panel"><div className="b30-bar"><b>{p.file}</b>
 <button className="cp-primary" onClick={()=>save(p.file,new Blob([Uint8Array.from(atob(p.archive),x=>x.charCodeAt(0))]))}>导出 .epro2</button>
 {q?.current.scenarioBOM!=null&&<strong className="cp-sum">{q.boards} 套元件参考价 {money(q.current.scenarioBOM)} {q.currency}</strong>}
 <small>34 × {p.height} mm · {p.rows.length} 件 · {p.counts.nets} 网</small></div>
 {p.connectors&&<Header42 key={p.sha256+policy} p={p} api={api} save={save} wait={wait} apply={v=>{
   priceFile(undefined);setInputs([]);selectPolicy('strict');add(v)
 }}/>}
 {p.connectors?.binding==='CAD_PROFILE'&&<Budget45 key={p.sha256+'-'+index+'-'+!!(book||inputs.length)} p={p} api={api} save={save} wait={wait} custom={!!book||inputs.length>0}
 apply={(v,n)=>{selectPolicy('strict');count(String(n));add(v)}}/>}
 {p.native&&<Native36 p={p} download={()=>save('S36_'+p.file+'_template.json',new Blob([JSON.stringify(p.quoteTemplate,null,2)],{type:'application/json'}))}/>}
 {lanes(p.spec,old?.spec)}{p.file.startsWith("CP42_")&&<Channel57 key={p.sha256} drawing={p.diagram} rows={p.rows} lanes={p.spec.lanes}/>}<div className="b30-view"><Sheet d={p.diagram}/><Board key={p.sha256} geometry={p.geometry} width={34} height={p.height}/></div>
 <details><summary>查看 BOM 和工程散列</summary><code>{p.sha256}</code>
 {p.rows.map(r=><p key={r.ref}>{r.ref}　{r.value}　{r.model}　{r.supplier}</p>)}</details></section>
 <section className="b30-panel" aria-label="物料核价"><div className="b30-bar"><b>物料核价</b><label>板数 <input aria-label="混合板数量" type="number" min="1" max="10000" value={lot} onChange={e=>{clearQuote();preview(undefined);count(e.target.value)}}/></label>
 <button disabled={!/^[1-9]\d{0,3}$|^10000$/.test(lot)} className="cp-primary" onClick={()=>runPrice(async()=>{
 const response=await api({op:'review36',archive:p.archive,previous:old?.archive??null,count:Number(lot),book:book?.raw??null},'/api/studio/reopen')
 if(response.quote.current.sha256!==p.sha256||response.quote.previous?.sha256!==old?.sha256)throw Error('工程与报价不匹配')
 quote(response.quote)
 })}>重新核价</button>
 {book?<button onClick={()=>{preview(undefined);clearQuote();priceFile(undefined)}}>移除 {book.name}</button>:<label className="b30-file">导入含税报价 JSON<input type="file" accept=".json" onChange={e=>{
 const f=e.target.files?.[0];e.target.value='';if(f)runPrice(async()=>{preview(undefined);if(f.size>12000)throw Error('报价表超过 12 KB')
 const raw=await f.text();if(!raw.trim().startsWith('{'))throw Error('报价表无效');setInputs([]);priceFile({name:f.name,raw})})}}/></label>}
 </div>
 {quoteError&&<p role="alert" data-testid="quote-error" className="rv-quote-error"><strong>核价失败</strong>　{quoteError}</p>}
 {inputs.length>0&&<p>下方供应商文件只用于多器件比价。本栏仍使用公开美元快照。</p>}
 {!q&&!quoteError&&<p>默认使用 LCSC 美元阶梯价快照。上传同日含税报价后前后两版使用同一张表。切换版本后请重新核价。</p>}
 {q&&<><Costs33 q={q}/>
 {policy==='cost'&&q.option&&<OptionPanel option={q.option} currency={q.currency} preview={s=>run(async()=>{
   change(s)
   const next=await req({text:s,before:p.spec,provider:'local',consent:false})
   if(next.spec.lanes!==p.spec.lanes||next.spec.family!==q.option?.family)throw Error('换料范围不匹配')
   preview(next)
   if(typeof document!=='undefined')document.querySelector('.mx33 .b30-panel')?.scrollIntoView({block:'start'})
 })}/>}
 <button onClick={()=>save('S36_'+p.file+'.json',new Blob([JSON.stringify({release:false,quote:q,openedSHA256:p.sha256},null,2)]))}>导出核价记录</button></>}</section>
 {p.library37&&<Supply39 mode={policy} select={value=>{preview(undefined);selectPolicy(value)}} key={policy+'-'+p.sha256+'-'+lot+'-'+(book?'single':'multi')} p={p} lot={lot} api={api} save={save} wait={wait} apply={add}
 inputs={book?[{name:book.name,text:book.raw,format:'json'}]:inputs} setInputs={setInputs} locked={!!book}/>}</>}
 </fieldset></div>
}
