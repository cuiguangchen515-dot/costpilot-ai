import type {Grade} from './Quality'
import {useState} from 'react'

type Part={Nominal:string,Value:string,Supplier:string}
type Metric={label:string,value:number,unit:string}
type Change={ref:string,command:string,old:Part,new:Part,before:Metric,after:Metric,
  impact:{nets:string[],neighbors:string[],tracks:string[],vias:string[]}}
export type Revision={quality:Grade,status:string,version:number,history:Change[],file:string,sha256:string,graph:{
  schematic?:import('./RcSheet').Sheet
  parts:Record<string,{pins:Record<string,string>,nominal:string,channel:string}>,
  nets:Record<string,{tracks:string[],vias:string[],pins:string[]}>,
  metric?:Metric,options:Record<string,Part[]>}}
type Preview={plan:Change,ticket:string}
export function Editor({view,disabled,request,targetHz}:{targetHz?:number,view?:Revision,disabled:boolean,
  request:(op:string,data:object)=>Promise<any>}){
  const [ref,select]=useState('')
  const [text,write]=useState('')
  const [preview,stage]=useState<Preview>()
  const [msg,show]=useState('')
  if(!view)return <button className="cp-outline cp-wide" disabled={disabled}
    onClick={()=>request('inspect',{})}>查看工程与修改参数</button>
  const {graph:g,history,version}=view
  const refs=Object.keys(g.parts)
  const active=ref||Object.keys(g.options)[0]||refs[0]
  const part=g.parts[active]
  const plan=preview?.plan
  function change(t:string){write(t);show('');stage(undefined)}
  async function run(op:string){
    show('');stage(undefined)
    const extra=op==='preview'?{text}:op==='apply'?{ticket:preview?.ticket}:{}
    const r=await request(op,{version,...extra})
    if(!r)return
    if(r.status==='PREVIEW'){select(r.plan.ref);stage(r)}
    else if(r.status==='APPLIED'||r.status==='ROLLED_BACK'){
      write('');show(r.status==='APPLIED'?'已应用 · 无关记录一致，请下载当前版本。':'已撤销 · 已恢复上一个工程原件。')
    }else show(r.status+' · '+(r.question||r.reason))
  }
  return <section className="cp-edit">
    <div className="cp-rail"><h3>工程关联</h3><small>{history.length?'修改 '+history.length+' 次':'原始版本'}</small>
      <select aria-label="查看位号" value={active} onChange={e=>{select(e.target.value);change('')}} disabled={disabled}>
        {refs.map(r=><option key={r}>{r}</option>)}</select></div>
    <p><b>{active} · {part.nominal||'无标称值'}</b> <small>通道 {part.channel}</small></p>
    {Object.entries(part.pins).map(([num,n])=>{
      const net=g.nets[n]
      return <details key={num}><summary>{active}.{num} → {n||'未连接'} · {net.tracks.length} 段走线 · {net.vias.length} 个过孔</summary>
        <small>{net.pins.join(' / ')}<br/>走线 ID {net.tracks.join('、')||'无'}<br/>过孔 ID {net.vias.join('、')||'无'}</small></details>})}
    {g.metric&&<p>{g.metric.label} <strong>{g.metric.value} {g.metric.unit}</strong></p>}
    {Object.keys(g.options).length?<div>
      <h3>修改参数</h3>
      <small>本地解析 · 选择候选型号或输入单条修改指令</small>
      <div className="cp-swap">{Object.entries(g.options).map(([r,choices])=>choices.filter(x=>x.Nominal!==g.parts[r].nominal).map(x=>
        <button key={r} disabled={disabled} onClick={()=>{select(r);change(r+' 换成 '+x.Value)}}>{r} → {x.Nominal}{r[0]==='C'?'F':'Ω'} · {x.Value}</button>))}</div>
      <input aria-label="修改指令" value={text} disabled={disabled} maxLength={96} onChange={e=>change(e.target.value)} placeholder={g.options.C1?'把 R1 改为 68 kΩ':'把 R1 改为 10 kΩ'}/>
      <div className="cp-rail"><button className="cp-outline" disabled={disabled||!text.trim()} onClick={()=>run('preview')}>预览影响</button>
        <button disabled={disabled||!history.length} onClick={()=>run('undo')}>撤销上一步</button></div>
      {msg&&<p role="status">{msg}</p>}
      {plan&&<div className="cp-delta">
        <b>{plan.ref} · {plan.old.Nominal} → {plan.new.Nominal}</b>
        <p>{plan.old.Value} → {plan.new.Value}</p><p>{plan.old.Supplier} → {plan.new.Supplier}</p>
        <p>{plan.before.label} · {plan.before.value} → {plan.after.value} {plan.after.unit}</p>
        {targetHz!==undefined&&targetHz>0&&plan.after.unit==='Hz'&&<p className="cp-warn">
          需求 {targetHz} Hz · 修改后相对目标偏差 {((plan.after.value/targetHz-1)*100).toFixed(2)}%。未验证等效，不能据此认定降本。</p>}
        <p>涉及 {plan.impact.nets.join('、')}，相邻器件 {plan.impact.neighbors.join('、')}</p>
        <p>核对 {plan.impact.tracks.length} 段走线、{plan.impact.vias.length} 个过孔，几何保持不变。</p>
        <p className="cp-warn">原始目标可能不再满足。仅核对模板与焊盘匹配，未验证电气等效。已有报价将在应用后按当前物料重算。</p>
        <button className="cp-primary cp-wide" disabled={disabled} onClick={()=>run('apply')}>确认应用修改</button>
      </div>}
      {history.length>0&&<ol>{history.map((x,i)=><li key={i}>{x.command}</li>)}</ol>}
    </div>:<p>当前电路仅支持查询。RC 和 LED 示例可修改指定器件。</p>}
  </section>
}
