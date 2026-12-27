import {useState} from 'react'
import {Board,type Geometry} from './Board'
import {Sheet,type Drawing} from './Sheet18'
import './active60.css'

type Quote={boards:number,pricedSubtotal:number|null,missing:Record<string,string>,lines:Record<string,{refs:string[],subtotal:number|null,reason?:string}>}
type Plan={file:string,variant:string,quote:Quote,changed:string[]}
type Item={archive:string,file:string,sha256:string,variant:string,receipt?:object,quote:Quote,geometry:Geometry,diagram:Drawing,
 rows:{ref:string,value:string,supplier:string,model:string}[],counts:{parts:number,pins:number,nets:number,tracks:number,vias:number}}
type Props={api:(q:object,path?:string)=>Promise<any>,save:(name:string,data:Blob)=>void}
const money=(v:number|null)=>v===null?'—':(v/10000).toFixed(4)
const messages:Record<string,string>={NO_CHANGE:'当前增益与目标相同。',UNSUPPORTED_TEXT:'请输入“增益改成两倍”或“增益改成三倍”。',
 STALE:'预览已失效，请重新预览。',ACTIVE60_BLOCKED:'工程未通过核对，请使用本页原样导出的 CP60 文件。'}
function Price({q}:{q:Quote}){
 const gaps=Object.keys(q.missing)
 return <div className="a60-price">
 <b>{q.boards} 套 · 已计价小计 {money(q.pricedSubtotal)} USD</b>
 <span>缺价或库存不足 {gaps.length} 种 · 整板未核价</span>
 <p>{gaps.join('、')}。本地参考快照，缺项不按零元计算，不能据此计算节省或采购。</p>
 </div>
}
export function Active60({api,save}:Props){
 const [stack,setStack]=useState<Item[]>([])
 const [idx,setIdx]=useState(-1)
 const [text,write]=useState('标准增益两倍')
 const [qty,count]=useState('100')
 const [plan,show]=useState<{info:Plan,ticket:string}>()
 const [busy,wait]=useState(false)
 const [error,warn]=useState('')
 const p=stack[idx]
 const call=(q:object)=>api({op:'active60',...q},'/api/studio/reopen')
 const reset=()=>{show(undefined);warn('')}
 function go(i:number,h=stack){
  reset();setIdx(i);write(h[i].variant==='G2'?'增益改成三倍':'增益改成两倍');count(String(h[i].quote.boards))
 }
 function push(v:Item){
  const h=[...stack.slice(0,idx+1),v].slice(-12)
  setStack(h);go(h.length-1,h)
 }
 async function run(fn:()=>Promise<void>){
  reset();wait(true)
  try{await fn()}catch(e){warn(messages[(e as Error).message]||'操作未完成，请检查文件或本地服务。')}finally{wait(false)}
 }
 const valid=/^([1-9][0-9]{0,3}|10000)$/.test(qty)
 function design(confirm=false){
  return run(async()=>{
   const res=await call({action:confirm?'confirm':'preview',text,boards:Number(qty),before:p?.archive??null,...(confirm?{ticket:plan?.ticket}:{})})
   if(!confirm&&res.status==='PREVIEW')show(res)
   else if(confirm&&res.status==='GENERATED'&&res.receipt.ticket===plan?.ticket&&res.project.sha256===res.receipt.sha256)
    push({...res.project,receipt:res.receipt})
   else throw Error('STALE')
  })
 }
 async function open(f:File){
  if(f.size>375000)throw Error('ACTIVE60_BLOCKED')
  let bytes=''
  for(const v of new Uint8Array(await f.arrayBuffer()))bytes+=String.fromCharCode(v)
  const res=await call({action:'open',archive:btoa(bytes),boards:Number(qty)})
  if(res.status!=='IMPORTED')throw Error('ACTIVE60_BLOCKED')
  push(res.project)
 }
 return <div className="bank30 mx33 a60"><fieldset disabled={busy}>
 <section className="b30-panel">
 <div className="b30-bar"><b>有源信号板 · CP60</b><span>58 × 45 mm · 双层</span>
 <button disabled={idx<1} onClick={()=>go(idx-1)}>撤销</button><button disabled={idx+1>=stack.length} onClick={()=>go(idx+1)}>重做</button>
 <label className="b30-file">重开 CP60<input aria-label="重开 CP60" type="file" accept=".epro2" disabled={!valid} onChange={e=>{
 const f=e.target.files?.[0];e.target.value='';if(f)return run(()=>open(f))}}/></label></div>
 <div className="a60-blocks">{[['01 · 供电','J1 · 5 V 转 3.3 V'],['02 · 模拟调理','J2 → RC → 运放 → J3'],['03 · 指示灯','J4 → MOS → D2'],['04 · 无源低通','J5 → RC → J6']].map(([t,v])=><div key={t}><strong>{t}</strong>{v}</div>)}</div>
 <p>本地固定拓扑 · 可改同相增益。J4 独立控制指示灯。仅作软件设计核对，未验证实物。</p>
 <div className="b30-bar">{['增益改成两倍','增益改成三倍'].map(v=><button key={v} onClick={()=>{reset();write(v)}}>{v}</button>)}
 <label>套数 <input aria-label="有源板套数" value={qty} inputMode="numeric" onChange={e=>{reset();count(e.target.value)}}/></label></div>
 <textarea rows={2} maxLength={60} aria-label="有源板指令" value={text} onChange={e=>{reset();write(e.target.value)}}/>
 <div className="b30-bar"><button className="cp-primary" disabled={!valid||!text.trim()} onClick={()=>design()}>预览有源板</button>
 {!valid&&<span>请填写 1 至 10000 套。</span>}{busy&&<span>正在回读工程…</span>}</div>
 {error&&<p role="alert">{error}</p>}
 {plan&&<div className="a60-plan"><b>{plan.info.file}　标称增益 ×{plan.info.variant.slice(1)}</b>
 <p>{plan.info.changed.length?'仅更改 R3，网络与布线保持不变。功能改变，暂停降本比较。':'生成独立的嘉立创原理图和 PCB。'}</p>
 <Price q={plan.info.quote}/><button className="cp-primary" onClick={()=>design(true)}>确认生成有源板</button></div>}
 </section>
 {p&&<><section className="b30-panel">
 <div className="b30-bar"><b>{p.file}</b>
 <button className="cp-primary" onClick={()=>save(p.file,new Blob([Uint8Array.from(atob(p.archive),c=>c.charCodeAt(0))]))}>导出有源板工程</button>
 {p.receipt&&<button onClick={()=>save(p.file+'.json',new Blob([JSON.stringify(p.receipt,null,2)],{type:'application/json'}))}>导出设计记录</button>}</div>
 <p>{p.counts.parts} 件 · {p.counts.pins} 脚 · {p.counts.nets} 网 · {p.counts.tracks} 段走线 · {p.counts.vias} 个过孔</p>
 <p className="a60-warn">内部连通性已检查 · 嘉立创原生 DRC 待验。请在原生工程中重铺双面 GND，核查网表和飞线。</p>
 <Sheet d={p.diagram}/><Board key={p.sha256} geometry={p.geometry} width={58} height={45}/>
 </section>
 <section className="b30-panel"><div className="b30-bar"><b>物料与核价</b>
 <button disabled={!valid} onClick={()=>run(async()=>{
 const res=await call({action:'open',archive:p.archive,boards:Number(qty)})
 if(res.project.sha256!==p.sha256)throw Error('STALE')
 setStack(stack.map((x,i)=>i===idx?{...x,quote:res.project.quote}:x))
 })}>重新核价</button></div>
 <Price q={p.quote}/>
 <details><summary>查看 25 个位号的物料表</summary>
 <div className="rv-scroll"><table><thead><tr><th>位号</th><th>标称</th><th>型号</th><th>料号</th><th>报价状态</th></tr></thead>
 <tbody>{p.rows.map(v=><tr key={v.ref}><th>{v.ref}</th><td>{v.value}</td><td>{v.model}</td><td>{v.supplier}</td><td>{p.quote.missing[v.supplier]?'未计价':'已计价'}</td></tr>)}</tbody></table></div></details>
 <small>设计记录保留生成时的套数。重新核价只更新本页。刷新前请导出工程。</small>
 </section></>}
 </fieldset></div>
}
