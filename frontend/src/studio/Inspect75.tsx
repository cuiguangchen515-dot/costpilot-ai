import {useState} from 'react'
import {Board,type Geometry} from './Board'
import {Canvas75,type Probe} from './Canvas75'
import {Diagram,type Drawing} from './Sheet18'
import {RouteBoard,type Routes} from './Routes66'
import './inspect75.css'

type Project={
 variant:string,geometry:Geometry,diagram:Drawing,routes?:Routes,sha256:string,
 quote:{boards:number},rows:{ref:string,value:string,model:string,supplier:string}[]
}
const names:Record<string,string>={'2L':'双层板','4L':'四层板',ADC:'模拟输入',LED:'状态灯',G2:'增益 ×2',G3:'增益 ×3'}
const instruction:Record<string,string>={'2L':'改为四层板','4L':'改回双层板',ADC:'PA2 改为状态灯',LED:'PA2 改为 ADC 输入',G2:'增益改成三倍',G3:'增益改成两倍'}
const order=(a:string,b:string)=>a.localeCompare(b,'en',{numeric:true})
const refOf=(id:string)=>id.split('.')[0]
export function changes75(before:Project,p:Project){
 const a=before.geometry,b=p.geometry
 const changes:string[]=[]
 if(before.quote.boards!==p.quote.boards)changes.push(before.quote.boards+' → '+p.quote.boards+' 套')
 const rows=new Map(before.rows.map(r=>[r.ref,r]))
 for(const r of p.rows){
  const old=rows.get(r.ref)
  if(!old)changes.push('新增 '+r.ref)
  else if(old.value!==r.value)changes.push(r.ref+' '+old.value+' → '+r.value)
  else if(old.supplier!==r.supplier)changes.push(r.ref+' '+old.supplier+' → '+r.supplier)
  rows.delete(r.ref)
 }
 for(const ref of rows.keys())changes.push('移除 '+ref)
 const nets=new Map(a.pads?.map(([id,n])=>[id,n]))
 for(const [id,n] of b.pads??[]){
  if(nets.has(id)&&nets.get(id)!==n)changes.push(id+' '+nets.get(id)+' → '+n)
 }
 const same=(v:unknown,w:unknown)=>JSON.stringify(v)===JSON.stringify(w)
 if(before.sha256===p.sha256)changes.push('工程文件字节一致')
 else{
  if(!same(a.lines,b.lines)||!same(a.vias,b.vias))changes.push('走线或过孔已变化')
  else changes.push('走线与过孔不变')
  if(!same(a.pads,b.pads))changes.push('焊盘或网络已变化')
 }
 return changes
}
export function Inspect75({project:p,previous}:{project:Project,previous?:Project}){
 const g=p.geometry,d=p.diagram,pads=g.pads??[]
 const [selection,set]=useState({net:'',refId:'',pin:''})
 const [zoom,scale]=useState(1)
 const [pcb,switchTo]=useState(false)
 const {net,refId,pin}=selection
 const pick:Probe['pick']=(net,refId='',pin='')=>set({net,refId,pin})
 const [locate,recenter]=useState(0)
 const probe={net,refId,pin,pick,zoom,locate}
 const nets=Array.from(new Set(pads.map(row=>row[1]))).sort(order)
 const parts=[...p.rows].sort((a,b)=>order(a.ref,b.ref))
 const part=parts.find(r=>r.ref===refId)
 const linked=pads.filter(([id,n])=>net?n===net:refId&&refOf(id)===refId)
 const lines=g.lines.filter(l=>!net||l[5]===net)
 const vias=g.vias.filter(v=>!net||v[3]===net)
 const mm=lines.reduce((v,[x,y,u,w])=>v+Math.hypot(x-u,y-w),0)
 const points=d.terminals?.filter(([id,n])=>pin?id===pin:net?n===net:refId&&refOf(id)===refId)??[]
 const anchor=points.length?[2,3].map((i,j)=>(points.reduce((s,t)=>s+Number(t[i]),0)/points.length-24)/(j?780:1122)):undefined
 const terminal=pin?d.terminals?.find(t=>t[0]===pin):undefined
 const land=pin?pads.find(t=>t[0]===pin):undefined
 const amp=p.variant==='G2'||p.variant==='G3'
 const cmd=instruction[p.variant]
 const partList=parts.map(r=><option key={r.ref} value={r.ref}>{r.ref} · {r.value}</option>)
 return <section className="iv75" aria-label="原理图与 PCB 联查">
  {previous&&<div className="iv75-diff" aria-label="与上一版对照">
   <b>上一版对照　{names[previous.variant]} → {names[p.variant]}</b>
   <div>{changes75(previous,p).map(s=><span key={s}>{s}</span>)}</div>
  </div>}
  <div className="iv75-bar">
   <div className="iv75-tabs">{[false,true].map(v=><button type="button" key={String(v)}
    aria-pressed={v===pcb} onClick={()=>switchTo(v)}>{v?'PCB':'原理图'}</button>)}</div>
   <label>网络<select aria-label="高亮网络" value={net} onChange={e=>pick(e.target.value)}>
    <option value="">全部网络</option>{nets.map(n=><option key={n}>{n}</option>)}</select></label>
   <label>位号<select aria-label="定位位号" value={refId} onChange={e=>pick('',e.target.value)}>
    <option value="">全部位号</option>{partList}</select></label>
   <button type="button" onClick={()=>{pick('');scale(1)}}>复位</button>
   {zoom>1&&<button type="button" className="cp-outline" onClick={()=>recenter(v=>v+1)}>重新定位</button>}
   <div className="iv75-tabs iv75-zoom">{[1,2,4,8].map(z=><button type="button" key={z}
    aria-pressed={zoom===z} onClick={()=>scale(z)}>{z===1?'适配':z+'×'}</button>)}</div>
  </div>
  <div className="iv75-readout">
   <div aria-live="polite">
    <b>{net||refId||'全板'}</b>
    {part&&<span>{part.ref} · {part.value}{part.value!==part.model?' · '+part.model:''} · {part.supplier}</span>}
    {terminal&&land&&<span>{pin} · 引脚 {terminal[4]} · 焊盘中心 ({land[2]}, {land[3]}) mm</span>}
    {(!refId||net)&&<span>全部层合计 · {net?linked.length:pads.length} 个焊盘 · {lines.length} 段走线 · {mm.toFixed(2)} mm · {vias.length} 个过孔</span>}
    {refId&&!net&&<span>{linked.length} 个引脚 · 选择下方引脚追踪网络</span>}
   </div>
   {linked.length>0?<div className="iv75-pins">{linked.map(([id,n])=>
    <button type="button" key={id} aria-pressed={pin===id} onClick={()=>pick(n,refOf(id),id)}>
     {id} · {n}</button>)}</div>:<div>点击图中位号、网络名、走线或焊盘，也可用上方列表定位。切换视图保留选择。</div>}
  </div>
  {pcb?<div className="iv75-board">
   {p.routes?<RouteBoard routes={p.routes} geometry={g} probe={probe}/>:<Board geometry={g} width={amp?58:42} height={amp?45:29} probe={probe}/>}
   <div className="iv75-legend"><span>顶层</span><span>底层</span>{p.routes?.stack.length===4&&<span>内层</span>}
   <span>焊盘 / 过孔</span><span>{amp?'58 × 45':'42 × 29'} mm · 不含铺铜渲染</span></div>
  </div>:<Canvas75 probe={probe} anchor={anchor}><Diagram d={d} probe={probe} focus={refId}/></Canvas75>}
  <div className="iv75-footer">
   <span>{zoom>1?'可滚动查看，按「适配」恢复全图。':''}{pcb?'线长按工程中心线计算。':'按工程坐标回读，字体和图框为示意。'}</span>
   <button type="button" className="cp-outline" onClick={e=>{
    const input=e.currentTarget.closest('.a60')?.querySelector('textarea')
    if(input){input.focus({preventScroll:true});input.scrollIntoView({block:'center'});input.select()}
   }}>返回修改区</button>
  </div>
  <p>可用指令「{cmd}」。请在修改区预览并确认，再核对两版变化。图中选择只用于查看。</p>
 </section>
}
