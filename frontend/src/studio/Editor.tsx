import type {Grade} from './Quality'
import {useState} from 'react'
import {Materials, type Readback} from './Materials'

type Part={Nominal:string,Value:string,Supplier:string}
type Metric={label:string,value:number,unit:string}
type Change={frequencyGoal?:{hz:number,tolerancePct:number,idealHz:number,errorPct:number,channels:string[]},channel?:string,steps?:Change[],ref:string,command:string,old:Part,new:Part,before:Metric,after:Metric,
  impact:{nets:string[],neighbors:string[],tracks:string[],vias:string[]}}
export type Revision={archive?:string,quality:Grade,status:string,version:number,timeline:{index:number,command:string,file:string,sha256:string}[],history:Change[],file:string,sha256:string,graph:{
  diagram?:import('./Sheet18').Drawing,geometry?:import('./Board').Geometry,
  filters?:{ref:string,nominal:string,channel:string,hz:number,supplier:string}[],materials?:Readback,schematic?:import('./RcSheet').Sheet
  parts:Record<string,{supplier?:string,pins:Record<string,string>,nominal:string,channel:string}>,
  nets:Record<string,{tracks:string[],vias:string[],pins:string[]}>,
  metric?:Metric,options:Record<string,Part[]>}}
export type Preview={plan:Change,ticket:string}
export function Editor({view,disabled,request,count,fill}:{count?:string,fill:(s:string)=>void,view?:Revision,disabled:boolean,
  request:(op:string,data:object)=>Promise<any>}){
  const [ref,select]=useState('')
  if(!view)return <button className="cp-outline cp-wide" disabled={disabled}
    onClick={()=>request('inspect',{})}>查看工程与修改参数</button>
  const {graph:g,history}=view
  const refs=Object.keys(g.parts)
  const active=ref||Object.keys(g.options)[0]||refs[0]
  const part=g.parts[active]
  return <section className="cp-edit">
    <div className="cp-rail"><h3>工程关联</h3><small>{history.length?'修改 '+history.length+' 次':'原始版本'}</small>
      <select aria-label="查看位号" value={active} onChange={e=>{select(e.target.value)}} disabled={disabled}>
        {refs.map(r=><option key={r}>{r}</option>)}</select></div>
    <p><b>{active} · {part.nominal||'无标称值'}</b> <small>通道 {part.channel}</small></p>
    {part.supplier&&<small>工程物料 · {part.supplier}</small>}
    {g.schematic&&g.parts.C1?.supplier==='C2170129'&&<p className="cp-warn">C1 评审候选 · 焊盘适配、有效容值、库存和报价待核实。未继承原工程 DRC。</p>}
    {Object.entries(part.pins).map(([num,n])=>{
      const net=g.nets[n]
      return <details key={num}><summary>{active}.{num} → {n||'未连接'} · {net.tracks.length} 段走线 · {net.vias.length} 个过孔</summary>
        <small>{net.pins.join(' / ')}<br/>走线 ID {net.tracks.join('、')||'无'}<br/>过孔 ID {net.vias.join('、')||'无'}</small></details>})}
    {g.metric&&<p>{g.metric.label} <strong>{g.metric.value} {g.metric.unit}</strong></p>}
    {g.materials&&<Materials data={g.materials} count={count||''} file={view.file} digest={view.sha256}/>}
    {Object.keys(g.options).length?<div>
      <h3>修改参数</h3>
      <small>点选后在左侧对话预览，确认前不改图。</small>
      <div className="cp-swap">{Object.entries(g.options).map(([r,choices])=>choices.filter(x=>g.parts[r].supplier?x.Supplier!==g.parts[r].supplier:x.Nominal!==g.parts[r].nominal).map(x=>
        <button key={r+x.Supplier} disabled={disabled} onClick={()=>{select(r);fill(r+' 换成 '+x.Value)}}>{x.Nominal===g.parts[r].nominal?'同标称换型 · ':''}{r} → {x.Nominal}{r[0]==='C'?'F':'Ω'} · {x.Value}</button>))}</div>
      {g.options.C1&&g.options.R1&&<button className="cp-outline cp-wide" disabled={disabled}
        onClick={()=>fill('把 R1 改为 68 kΩ，同时把 C1 换成 C0603C153K1RACTU')}>填入 R1 + C1 联动修改示例</button>}
    </div>:g.filters?<div>
      <h3>八路输入滤波</h3><p>点选通道填入指令，支持连续范围。10 nF 恢复原规格（料号待绑定），15 nF 使用 C2170129 评审候选。</p>
      <div className="cp-swap">{g.filters.map(f=><button disabled={disabled} key={f.ref} onClick={()=>fill('把 '+f.channel+' 的滤波电容改为 '+(f.nominal==='10n'?'15':'10')+' nF')}>
        {f.channel} · {f.ref} · {f.nominal}F · {f.hz} Hz</button>)}</div>
      <button className="cp-outline cp-wide" disabled={disabled} onClick={()=>fill('把 CH0 到 CH3 的滤波电容改为 15 nF')}>填入四路修改</button>
      <small>可按完整型号输入 0603B103K500NT，作为 10 nF 换型候选。材料属性需复核。</small></div>:<p>该电路支持只读查询及可用的优化副本。</p>}
  </section>
}
