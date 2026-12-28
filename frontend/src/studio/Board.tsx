import {Canvas75,type Probe} from './Canvas75'
import {useState} from 'react'
export type Geometry = {
  pads?:[string,string,number,number,number,number][]
  silks?:[string,number,number,number][]
  schematic?:import('./RcSheet').Sheet
  lines:[number,number,number,number,number,string,number][]
  vias:[number,number,number,string][]
  refs:[string,number,number][]
}
export function Board({geometry:g,width:w,height:h,staticView=false,layerName,probe}:{probe?:Probe,layerName?:string,geometry?:Geometry,width:number,height:number,staticView?:boolean}){
  const [local,select]=useState('')
  const focus=probe?probe.net:local
  const target=g?.pads?.filter(([id,n])=>probe?.pin?id===probe.pin:focus?n===focus:probe?.refId&&id.startsWith(probe.refId+'.'))??[]
  const trace=focus&&g?.lines.find(l=>l[5]===focus)
  const via=focus&&g?.vias.find(v=>v[3]===focus)
  const anchor=target.length?[2,3].map((i,j)=>(1+target.reduce((s,t)=>s+Number(t[i]),0)/target.length)/((j?h:w)+2)):
   trace?[(1+trace[0])/(w+2),(1+trace[1])/(h+2)]:via?[(1+via[0])/(w+2),(1+via[1])/(h+2)]:undefined
  const wrap=(svg:JSX.Element)=>probe?<Canvas75 probe={probe} board anchor={anchor}>{svg}</Canvas75>:svg
  const nets=g ? Array.from(new Set([...g.lines.map(l=>l[5]),...g.vias.map(v=>v[3])])).sort() : []
  const spread=g && !probe && g.refs.length>0 && g.refs.length<=5 && g.refs.every(([,x,y])=>x>0&&x<w&&y>h*.30&&y<h*.74)
  const sorted=spread?[...g.refs].sort((a,b)=>a[1]-b[1]):[]
  return <section className="cp-board">
    {!probe&&<div className="cp-rail"><span><i/> {g?'走线回读':'工程预览'}</span>
      {g&&layerName&&!g.lines.length?<code>无独立走线</code>:g&&staticView?<code>{nets.join(" · ")}</code>:g?<select aria-label="高亮网络" value={focus} onChange={e=>select(e.target.value)}><option value="">全部网络</option>{nets.map(n=><option key={n}>{n}</option>)}</select>:<code>PCB · 示意图</code>}</div>}
    {g ? wrap(<svg viewBox={[-1,-1,w+2,h+2].join(' ')} className={spread?"cp-diagram cp-spread":"cp-diagram"} aria-label="工程线段和过孔坐标">
      <rect width={w} height={h} fill="#143e3c" stroke="#79ad97" strokeWidth=".14"/>
      {g.lines.map(([x,y,u,v,a,n,l],i)=><line key={i} data-net={probe?n:undefined} onClick={probe?()=>probe.pick(n):undefined} x1={x} y1={y} x2={u} y2={v} strokeWidth={a} strokeLinecap="round" stroke={l===1?'#94efc6':l===2?'#e5b977':'#a7cfff'} opacity={!focus||n===focus?1:.12}/>)}
      {g.vias.map(([x,y,r,n],i)=><circle key={i} data-net={probe?n:undefined} onClick={probe?()=>probe.pick(n):undefined} cx={x} cy={y} r={r/2} fill="#122829" stroke="#ffc982" strokeWidth=".18" opacity={!focus||n===focus?1:.12}/>)}
      {g.pads?.map(([id,net,x,y,pw,ph])=><g key={id} data-pin={probe?id:undefined} onClick={probe?()=>probe.pick(net,id.split('.')[0],id):undefined}
       opacity={focus?(net===focus?1:.15):probe?.refId&&!id.startsWith(probe.refId+'.') ? .25 : 1}>
       {probe&&(id===probe.pin||(!focus&&probe.refId&&id.startsWith(probe.refId+'.')))&&
        <rect x={x-pw/2-.15} y={y-ph/2-.15} width={pw+.3} height={ph+.3} fill="none" stroke="white" strokeWidth=".12"/>}
       <title>{id+' · '+net}</title>
       <rect x={x-pw/2} y={y-ph/2} width={pw} height={ph} fill="#f7c277" stroke="#ffe1a9" strokeWidth=".04"/>
       {id==='U1.1'&&<path d={`M${x-.4} ${y-.9}h.55v-.55z`} fill="white"/>}
      </g>)}
      {g.silks?g.silks.map(([ref,x,y,size])=><text key={ref} x={x} y={y} fontSize={size} data-ref={probe?ref:undefined}
        onClick={probe?()=>probe.pick('',ref):undefined} fontWeight={ref===probe?.refId?800:undefined}
        textAnchor="middle" dominantBaseline="central" fill={ref===probe?.refId?'#ffda39':'#fff7d8'} stroke="#143e3c" strokeWidth=".1" paintOrder="stroke">{ref}</text>):spread?sorted.map(([k,x,y],i)=>{
        const lx=(i+0.5)*w/sorted.length
        return <g key={k}>
          <path d={`M${lx},${h*.23} L${x},${y-.32}`} fill="none" stroke="#a3c6c0" strokeWidth={w/440}/>
          <circle cx={x} cy={y} r={w/100} fill="#f7feff" stroke="#173b3a" strokeWidth=".1"/>
          <text x={lx} y={h*.19} textAnchor="middle" fontWeight="600" fontSize={w/21} fill="white">{k}</text>
        </g>
      }):g.refs.map(([k,x,y])=><text key={k} x={x} y={y} textAnchor="middle" fontSize={w/33} fill="#fff" stroke="#102929" strokeWidth={w/115} paintOrder="stroke">{k}</text>)}
      </svg>) : <svg viewBox="0 0 410 174" className="cp-diagram" aria-label="示意电路板，等待生成">
      <g transform="translate(35 12)" fill="none" stroke="#6fc8a8" strokeWidth="1.4" strokeLinejoin="round">
        <rect x="37" y="8" width="266" height="137" rx="10" fill="#153f39" stroke="#72b79d"/>
        {[[50,21],[290,21],[50,132],[290,132]].map(([x,y])=><circle key={x+','+y} cx={x} cy={y} r="4" stroke="#9bcbaf"/>)}
        <path d="M4 49H95L112 66H154M4 97H87L105 79H153M62 97V117H118L141 94H163M81 49V32H145L167 54V70M178 67V36H218L231 49H335M185 80H240L257 97H335M181 93L206 118H267V97M213 36V67H186" strokeWidth="2.4"/>
        <path d="M110 66V98M233 48V100M206 118V81M115 117V128H180V87" strokeDasharray="4 3"/>
        {[62,278].map(x=><g key={x}><rect x={x-12} y="34" width="24" height="78" rx="3" fill="#163734" stroke="#87bba9"/>{[49,73,97].map(y=><circle key={y} cx={x} cy={y} r="6" fill="#132e2d" stroke="#d7bc80" strokeWidth="3"/>)}</g>)}
        {[110,233].map(x=><g key={x}><rect x={x-7} y="61" width="14" height="34" rx="2" stroke="#b3d6c8" fill="#0c2625"/><path d={'M'+x+' 66v1m0 22v1'} strokeWidth="9" stroke="#e0bd7d"/></g>)}
        <g stroke="#e8c987" strokeWidth="4">{[61,72,83,94].map(y=><path key={y} d={'M143 '+y+' h52'}/>)}</g>
        <rect x="151" y="47" width="36" height="57" rx="3" fill="#0e2223" stroke="#a7d3bd"/>
        <circle cx="159" cy="56" r="2" fill="#dbebd8" stroke="none"/>
        <g fontSize="10" fill="#aed5c3" stroke="none" textAnchor="middle"><text x="169" y="81">U1</text><text x="110" y="54">C1</text><text x="233" y="111">C2</text></g>
        {[4,335].map(x=><g key={x}>{[49,97].map(y=><circle key={y} cx={x} cy={y} r="3.5" fill="#183532"/>)}</g>)}
      </g></svg>}
    {!probe&&<div className="cp-board-note">{layerName?layerName+' · 走线与通孔 · 覆铜待原生重建':g?w+' × '+h+' mm · '+(g.pads?'焊盘、走线、过孔与位号 · 铺铜待原生重建':'仅显示走线、过孔与位号'):'生成后可按网络查看实际走线'}</div>}
  </section>
}
