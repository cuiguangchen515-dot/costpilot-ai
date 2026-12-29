import {useState} from 'react'

type Segment = [number,number,number,number]
export type Sheet = {
  lines:[...Segment,string][]
  rects:Segment[]
  strokes:Segment[]
  labels:[number,number,string,string][]
  pins:[number,number,string,string][]
  joints:[number,number,string][]
  hz:number
}

export function RcSheet({data,staticView=false}:{data:Sheet,staticView?:boolean}) {
  const [focus,setFocus]=useState('')
  const [large,setLarge]=useState(false)
  const inks:Record<string,string>={IN:'#126675',OUT:'#ad4a19',GND:'#495d79'}
  const alpha=(net:string)=>!focus||net===focus?1:0.14
  return <section className="cp-schematic" style={{background:'#f6faf9',padding:'14px',borderBottom:'1px solid #d3e3df'}}>
    <div className="cp-rail"><strong>原理图回读</strong>
      {!staticView&&<button className="cp-outline" aria-pressed={large} onClick={()=>setLarge(!large)}>{large?'适应宽度':'放大'}</button>}
      <b style={{fontVariantNumeric:'tabular-nums'}}>{data.hz} Hz</b>
    </div>
    <div style={{overflowX:'auto',margin:'10px 0',borderRadius:8,background:'white'}}>
      <svg role="img" aria-label="RC 低通，J1 经 R1 到 J2，C1 从输出接地" viewBox="153 230 864 306"
         style={{width:'100%',minWidth:large?800:0,display:'block'}} xmlns="http://www.w3.org/2000/svg">
        <g strokeWidth="3" strokeLinecap="round">
          {data.lines.map(([x,y,u,v,n],i)=><line key={i} x1={x} y1={y} x2={u} y2={v} stroke={inks[n]} opacity={alpha(n)}/>)}
          {data.joints.map(([x,y,n])=><circle key={n} cx={x} cy={y} r="6" fill={inks[n]} opacity={alpha(n)}/>)}
        </g>
        <g stroke="#183b3b" strokeWidth="3" fill="#f1f7f6">
          {data.rects.map(([x,y,w,h],i)=><rect key={i} x={x} y={y} width={w} height={h}/>)}
          {data.strokes.map(([x,y,u,v],i)=><line key={i} x1={x} y1={y} x2={u} y2={v} strokeLinecap="round"/>)}
        </g>
        <g textAnchor="middle" fontFamily="Arial,sans-serif">
          {data.labels.map(([x,y,v,k],i)=><text key={i} x={x} y={y+(k==='NET'&&v!=='GND'?-7:0)+7}
              fill={k==='NET'?inks[v]:'#16383a'} fontWeight={k==='Designator'?700:500}
              fontSize={k==='Designator'?26:22} opacity={k==='NET'?alpha(v):1}>{v}</text>)}
          {data.pins.map(([x,y,n,net],i)=><text key={i} x={x} y={y+5} fontSize="15" fill={inks[net]} opacity={alpha(net)}>{n}</text>)}
        </g>
      </svg>
    </div>
    {!staticView&&<div className="cp-rail">{['','IN','OUT','GND'].map(n=>
      <button key={n} type="button" aria-pressed={focus===n} className={focus===n?'cp-primary':'cp-outline'} onClick={()=>setFocus(n)}>{n||'全部'}</button>)}</div>}
    <small>理想截止频率 · 按当前工程坐标绘制，文字已放大。</small>
  </section>
}
