import {BusPreview,type Layout} from './BusPreview'
import {useState} from 'react'

type Issue={kind:string,side:string,target:string,other:string,unit:string,bounds:number[]}
export type Grade={decision:string,score:number|null,threshold:number,issues:Issue[],metrics:Record<string,number>,
  points:Record<string,number>,rules:string,sha256:string}
type Move={ref:string,dxMm:number,dyMm:number,center:number[],traces:number[][],labels:{x:number,y:number,size:number,angle:number}[]}
type Candidate={zones?:{groups:{label:string,refs:string[]}[],pins:number},optimization?:{moves:Move[],overlapsBefore:string[],overlapsAfter:string[],originalScore:number},
  combination?:{target:{layers:number},modules:string},layout?:Layout,quality:Grade,file:string,sha256:string,archive:string,source:string,changes:object[]}
const categories:[string,string,number][]=[['silk','丝印',35],['sheet','原理图',25],['alignment','对齐',15],['routing','走线',15],['vias','过孔',10]]
const names:Record<string,string>={SILK_HIDDEN:'位号隐藏或图层不符',SILK_OVERLAP:'位号重叠',SILK_VIA:'位号压过孔',
  SILK_PAD:'位号压焊盘',SILK_BODY:'位号与器件外形相交',BOARD_EDGE:'位号越过板框',SCH_HIDDEN:'标注缺失',
  SHEET_EDGE:'文字越过图框或进入标题栏',TEXT_OVERLAP:'文字重叠',FLAG_OVERFLOW:'网络名超出标记框',TRACE_ANGLE:'非常规走线角度'}

export function Quality({grade:g,disabled,make,save,bus,combo}:{combo?:boolean,bus:boolean,grade:Grade,disabled:boolean,
    make:(op:'lettering'|'layout'|'compose'|'optimize'|'organize')=>Promise<Candidate|undefined>,save:(name:string,blob:Blob)=>void}){
  const [copy,setCopy]=useState<Candidate>()
  const m=g.metrics
  if(g.score==null)return <div className="cp-warn">几何待核实 · 当前工程无法完整解析，验收已拦截。</div>
  const ok=g.decision==='GEOMETRY_OK'
  const canFix=g.issues.some(i=>i.kind==='FLAG_OVERFLOW'||(i.kind==='TEXT_OVERLAP'&&i.target.startsWith('J1/Designator'))||
    (i.kind==='SHEET_EDGE'&&i.target.startsWith('C17/Nominal')))
  const candidate=copy?.quality
  return <section className="cp-grade" aria-label="工程可读性">
    <div className="cp-rail"><h3>{copy?.layout?'原版可读性评分':'主工程可读性评分'}</h3><span className={ok?'cp-ok':'cp-hold'}>{ok?'几何达标 · 待 DRC':'验收拦截'}</span></div>
    <div className="cp-summary">
      <div><strong>{g.score}</strong><small> / 100</small><div className="cp-small">门槛 {g.threshold} 分</div></div>
      <div>{categories.map(([key,name,max])=><div className="cp-factor" key={key}>
        <span>{name}</span><progress value={g.points[key]} max={max}/><b>{g.points[key]} / {max}</b>
      </div>)}</div>
    </div>
    <div className="cp-totals"><span>总长 <b>{m.lengthMm} mm</b></span><span>过孔 <b>{m.vias}</b></span>
      <span>对齐 <b>{m.alignedPercent}%</b></span></div>
    {g.issues.length>0?<details open><summary>定位 {g.issues.length} 处几何风险</summary>
      {g.issues.map((i,k)=><div key={k} className="cp-finding">
        <b>{i.side} · {names[i.kind]||i.kind}</b><div>{i.target}{i.other&&' ／ '+i.other}</div>
        <small>{i.unit==='mm'?'板坐标 mm':'图纸坐标'} · {i.bounds.join('，')}</small></div>)}</details>
      :<small>{ok?'未发现所查文字冲突。':'文字检查已过，总分仍低于门槛。'}</small>}
    <details><summary>查看评分依据</summary>
      <p>检查 {m.silks} 个 PCB 位号、{m.texts} 项图纸文字。文字框按字高估算，以实际渲染复核。</p>
      <p>{m.aligned} / {m.parts} 个器件中心与其他器件同排或同列，容差 0.25 mm。</p>
      <p>非地线长 {m.nonGroundMm} mm，约为焊盘包围盒半周长之和的 {m.lengthRatio} 倍。非常规线段 {m.offAxis} 段。非地过孔 {m.signalVias} 个。</p>
      <small>{g.rules} · {g.sha256.slice(0,12)}</small>
    </details>
    {!ok&&<button className="cp-primary cp-wide" disabled={disabled} onClick={async()=>setCopy(await make('optimize'))}>综合优化 · 生成独立副本</button>}
    {combo&&<details><summary>扩展为同层数采集节点</summary>
      <p>使用 74 × 54 mm、3.3 V 独立模板，包含 ATtiny84A、MCP3008 和三个 I²C 模块。板框和功能均改变，不能据此比较降本。</p>
      <button disabled={disabled} className="cp-outline cp-wide" onClick={async()=>setCopy(await make('compose'))}>生成采集节点副本</button>
    </details>}
    {canFix&&!copy&&<button className="cp-outline cp-wide" disabled={disabled} onClick={async()=>setCopy(await make('lettering'))}>预览文字修正副本</button>}
    {bus&&<button className="cp-primary cp-wide d15-button" disabled={disabled} onClick={async()=>setCopy(await make('organize'))}>六区原理图 + PCB 联合优化</button>}
    {bus&&!copy?.layout&&<button className="cp-outline cp-wide" disabled={disabled} onClick={async()=>{
      const result=await make('layout')
      if(result)setCopy(result)
    }}>预览布局优化副本</button>}
    {candidate&&copy&&<div className="cp-revision" role="status">
      <b>{copy.zones?'功能分区副本':copy.combination?'采集节点 · '+copy.combination.target.layers+' 层':copy.optimization?'综合优化副本':copy.layout?'布局优化副本':'文字修正副本'} · {copy.optimization?.originalScore??g.score} → {candidate.score} 分</b>
      {copy.zones&&<><div className="d15-map">{copy.zones.groups.map(z=><div key={z.label}>{z.label}<br/><b>{z.refs.join(' · ')}</b></div>)}</div>
        <small>已按引脚复核 {copy.zones.pins} 条导线与网络标签。实际图面待原生复验。</small></>}
      {copy.combination&&<p>{copy.combination.modules} · 独立新工程，报价不完整</p>}
      {copy.optimization&&<div>
        <p>位号与顶层走线投影重叠 {copy.optimization.overlapsBefore.length} → {copy.optimization.overlapsAfter.length} 处。请在嘉立创中重铺并检查。</p>
        {copy.optimization.overlapsAfter.length>0&&<small>待查看 {copy.optimization.overlapsAfter.join('、')}</small>}
        {copy.optimization.moves.map(m=><details key={m.ref}><summary>{m.ref} · 位号移动 {m.dxMm} / {m.dyMm} mm</summary>
          <div className="cp-silk-pair">{m.labels.map((p,i)=><div key={i}><small>{i?'优化后':'优化前'}</small>
            <svg viewBox={[m.center[0]-4,m.center[1]-4,8,8].join(' ')} className="cp-silk-detail">
              {m.traces.map(([x,y,u,v,w],k)=><line key={k} x1={x} y1={y} x2={u} y2={v} strokeWidth={w} stroke="#68b8a8" strokeLinecap="round"/>)}
              <circle cx={m.center[0]} cy={m.center[1]} r=".12" fill="#d2f7f2"/>
              <text x={p.x} y={p.y} transform={'rotate('+p.angle+' '+p.x+' '+p.y+')'} textAnchor="middle" dominantBaseline="central" fontSize={p.size} fill="#ffdb77">{m.ref}</text>
            </svg></div>)}</div><small>工程坐标局部图，仅显示顶层线段、器件中心及位号。字体为近似显示。</small>
        </details>)}
      </div>}
      {copy.layout?<><small>副本几何达标 · 待原生 DRC</small><BusPreview plan={copy.layout} before={g} after={candidate}/></>:<p>{copy.changes.length} 处图纸标注字段变化，副本走线未变。{candidate.decision==='GEOMETRY_OK'?'等待原生 DRC。':'仍低于门槛，仅供排查。'}</p>}
      <button className="cp-primary cp-wide" disabled={disabled} onClick={()=>save(copy.file,new Blob([Uint8Array.from(atob(copy.archive),c=>c.charCodeAt(0))]))}>{copy.zones?'下载分区优化工程':copy.combination?'下载采集节点 .epro2':copy.optimization?'下载综合优化副本':copy.layout?'下载布局优化副本':'下载文字修正副本'}</button>
      <small>当前工作版本未替换。继续改件后请重新评分。</small>
    </div>}
    <button disabled={disabled} onClick={()=>save('Quality_'+g.sha256.slice(0,12)+'.json',new Blob([JSON.stringify({
      original:g,candidate:copy?{...copy,archive:undefined}:undefined,release:false},null,2)],{type:'application/json'}))}>导出评分记录</button>
  </section>
}
