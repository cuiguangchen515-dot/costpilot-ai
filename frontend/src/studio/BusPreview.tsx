import {useState} from 'react'
import type {Grade} from './Quality'

type Point=[number,number]
type View={power:[Point,Point][],vias:Point[],labels:Record<string,Point>}
export type Layout={profile:string,views:[View,View],evaluated:number,eligible:number,sharedVcc:number[],
  localMinGapMm:number,textOnlyScore:number}

export function BusPreview({plan,before,after}:{plan:Layout,before:Grade,after:Grade}){
  const [original,setOriginal]=useState(false)
  const v=plan.views[original?0:1]
  const focus=['C1',...plan.sharedVcc.flatMap(i=>['C'+i,'U'+i])]
  return <>
    <div className="cp-rail"><b>{plan.profile} · {original?'原版':'布局副本'} VCC</b>
      <button type="button" onClick={()=>setOriginal(!original)}>{original?'查看副本':'查看原版'}</button></div>
    <svg viewBox="-1 -1 50 34" className="cp-bus" aria-label="供电走线与过孔对比">
      <rect width={48} height={32} rx={.6} fill="#123c39"/>
      {v.power.map(([[x,y],[u,t]],i)=><line key={i} x1={x} y1={32-y} x2={u} y2={32-t} stroke="#98f5ce" strokeWidth=".25"/>)}
      {v.vias.map(([x,y],i)=><circle key={i} cx={x} cy={32-y} r={.43} fill="#11332f" stroke="#ffce73" strokeWidth=".2"/>)}
      {Object.entries(v.labels).map(([ref,[x,y]])=><text key={ref} x={x} y={32-y} textAnchor="middle" dominantBaseline="central"
        fontSize="1.18" fill={focus.includes(ref)?'#ffda8a':'#e0f2ed'}>{ref}</text>)}
    </svg>
    <small>仅显示 VCC 走线、过孔和器件中心。金色位号标出调整区域。</small>
    <div className="cp-bus-stats">{[['对齐率','alignedPercent','%'],['过孔','vias',' 个'],['总线长','lengthMm',' mm']].map(([title,k,unit])=>
      <div key={k}><span>{title}</span><b>{before.metrics[k]} → {after.metrics[k]}{unit}</b></div>)}</div>
    <p>修正标题并将 C1 与 J1、U2 对齐。{plan.sharedVcc.map(n=>'U'+n+' / C'+n).join('、')} 各共用一枚 VCC 过孔。地孔数量不变。</p>
    <p>评估 {plan.evaluated} 个组合，{plan.eligible} 个符合局部检查。所查最小间隙 {plan.localMinGapMm} mm。须重铺所有铜区并重新运行原生 DRC。</p>
  </>
}
