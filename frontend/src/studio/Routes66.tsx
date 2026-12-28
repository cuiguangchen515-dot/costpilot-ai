import type {Probe} from './Canvas75'
import {useState} from 'react'
import {Board,type Geometry} from './Board'
import './routes66.css'

export type Routes={baselineMm:number,lengthMm:number,savedMm:number,baselineVias:number,
  feasible:number,tested:number,r2X:number,uartInset:number,powerY:number,
  stack:{id:number,net:string,mm:number}[]}
const names:Record<number,string>={1:'顶层',15:'内层 1',16:'内层 2',2:'底层'}
export function RouteInfo({routes:r}:{routes:Routes}){
 return <section className="rt66" aria-label="走线对比">
  <div className="rt66-stats">
   <span>原双层板 · S63<strong>{r.baselineMm.toFixed(2)} mm</strong></span>
   <span>当前 {r.stack.length} 层方案<strong>{r.lengthMm.toFixed(2)} mm</strong></span>
   <span>走线缩短<strong>{r.savedMm.toFixed(2)} mm · {(100*r.savedMm/r.baselineMm).toFixed(1)}%</strong></span>
  </div>
  <p>固定板框、引脚和物料。{r.tested} 组候选中有 {r.feasible} 组通过内部检查，选用走线较短的方案。R2 中心横坐标 {r.r2X} mm，串口边线内收 {r.uartInset} mm，供电干线纵坐标 {r.powerY} mm。</p>
  <small>仅比较工程中的走线中心线长度，不计铺铜和过孔。板层变化需另外核价。</small>
 </section>
}
export function RouteBoard({routes,geometry:g,probe}:{routes:Routes,geometry:Geometry,probe?:Probe}){
 const [layer,pick]=useState(0)
 const selected=routes.stack.find(s=>s.id===layer)
 const view:Geometry=selected?{...g,lines:g.lines.filter(l=>l[6]===layer),
  pads:layer===1?g.pads:[],silks:layer===1?g.silks:[],refs:layer===1?g.refs:[]}:g
 return <section className="rt66" aria-label="逐层回读">
  <div className="rt66-layers">
   <button type="button" aria-pressed={!layer} onClick={()=>pick(0)}>全部层<small>走线与过孔</small></button>
   {routes.stack.map(s=><button type="button" key={s.id} aria-pressed={layer===s.id} onClick={()=>pick(s.id)}>
    {names[s.id]} · {s.net}<small>{s.mm.toFixed(3)} mm</small></button>)}
  </div>
  <p aria-live="polite">{selected?names[layer]+' · '+selected.net+' 铺铜区 · '+view.lines.length+' 段线':'全部铜层 · 按网络查看走线'} · {view.vias.length} 个通孔。{selected?.mm===0?'本层仅有覆铜区和过孔。':''}{probe?.net&&<strong>当前视图 · {probe.net} · {view.lines.filter(l=>l[5]===probe.net).length} 段走线 · {view.vias.filter(v=>v[3]===probe.net).length} 个过孔。 </strong>}{probe&&selected&&layer!==1?'位号与表贴焊盘仅在顶层和全部层显示。':''}铺铜区未渲染，须在嘉立创重铺确认。</p>
  <Board probe={probe} key={layer} geometry={view} width={42} height={29} layerName={selected?names[layer]:undefined}/>
 </section>
}
