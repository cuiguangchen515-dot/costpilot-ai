import {useEffect,useRef,useState} from 'react'
import Worker4 from '../pcb/layout.worker?worker&inline'
import archive from '../pcb/verified.json'
import {pins,box,type Board} from '../pcb/model'
import type {Result,Candidate} from '../pcb/solve'
import './pcb.css'

const canonical=(data:unknown)=>JSON.stringify(data,(_,v)=>v&&typeof v==="object"&&!Array.isArray(v)?Object.fromEntries(Object.entries(v).sort(([x],[y])=>x<y?-1:x>y?1:0)):v)
const title=['3.3 V 稳压','1.8 V 稳压','555 闪烁灯','555 四层验证']
type Verified=(typeof archive)[number]
const mm=(n:number)=>n.toFixed(2)
const color=(net:string)=>({GND:'#70d9c3',VIN:'#ffb159','5V':'#ffb159',VOUT:'#82baff',N_LED:'#fa8dad',N_DIS:'#d6afff',N_CTRL:'#80d4fc',N_OUT:'#f7dc76',N_TRIG:'#92ed9e'} as Record<string,string>)[net]??'#f6c888'
function download(filename:string,v:unknown){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([JSON.stringify(v,null,2)],{type:'application/json'}))
 a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000)
}
function Drawing({b,item,view,verified,net,choose,showBoxes}:{b:Board;item:Candidate;view:string;verified:Verified;net:string;choose:(s:string)=>void;showBoxes:boolean}){
 const {width:w,height:h}=b
 const actual=view==='copper'
 const paths=actual?verified.traces.map(t=>({net:t.net,points:t.points.map(p=>[...p,t.layer])})):item.trial?.paths??[]
 const labels=verified.labels as Record<string,number[]|undefined>
 const vias=actual?verified.vias.map(v=>({xy:v.at,net:v.net})):paths.flatMap(p=>p.points.filter((a,i,q)=>i&&q[i-1][2]!==a[2]).map(xy=>({xy,net:p.net})))
 const opacity=(n:string)=>!net||net===n?1:.15
 return <svg className="cp456-svg" role="img" aria-label={b.name+' 布局预览'} viewBox={[-1.35,-1.1,w+2.7,h+2.5].join(' ')}>
  <defs>
   <pattern id="pgrid" width="1" height="1" patternUnits="userSpaceOnUse"><circle cx=".5" cy=".5" r=".026" fill="#acdacc" opacity=".37"/></pattern>
  </defs>
  <rect width={w} height={h} fill="#103f40" stroke="#94dabc" strokeWidth=".05"/>
  <rect width={w} height={h} fill="url(#pgrid)"/>
  <rect x=".5" y=".5" width={w-1} height={h-1} fill="none" stroke="#72958b" strokeDasharray=".2 .16" strokeWidth=".025"/>
  <g fill="#8fa8b9" textAnchor="middle" fontSize=".45"><text x={w/2} y={h+.92}>{mm(w)} mm</text><text transform={'translate(-.65 '+h/2+') rotate(-90)'}>{mm(h)} mm</text></g>
  {b.keepouts.map((k,i)=><rect key={i} x={k.x-k.w/2} y={h-k.y-k.h/2} width={k.w} height={k.h} fill="#fe8c65" opacity=".5"/>)}
  {b.parts.map(p=>{
   const t=item.layout[p.ref],r=box(p,t)
   return <g key={p.ref}>
    {showBoxes&&<rect x={r.x-r.w/2} y={h-r.y-r.h/2} width={r.w} height={r.h} stroke="#fad381" strokeWidth=".04" strokeDasharray=".2 .1" fill="none"/>}
    <rect x={r.x-r.w/2+.25} y={h-r.y-r.h/2+.25} width={r.w-.5} height={r.h-.5} stroke="#94b7ae" strokeWidth=".045" fill="#09282e" fillOpacity=".55"/>
   </g>
  })}
  {view!=='base'&&paths.map((t,i)=><g key={i} opacity={opacity(t.net)} stroke={color(t.net)} fill="none" strokeLinecap="round">
    {t.points.slice(1).map(([x,y,z],j)=><line key={j} x1={t.points[j][0]} y1={h-t.points[j][1]} x2={x} y2={h-y} strokeWidth={actual?verified.traces[i].width:.105} strokeDasharray={z?'.17 .14':undefined}/>)}
  </g>)}
  {view!=='base'&&vias.map(({xy,net:n},i)=><circle key={i} cx={xy[0]} cy={h-xy[1]} r=".225" strokeWidth=".15" fill="#041826" stroke={color(n)} opacity={opacity(n)}/>)}
  {b.parts.map(p=>{
    const t=item.layout[p.ref],r=box(p,t),label=actual?labels[p.ref]:undefined
    return <g key={p.ref}>
     {pins(p,t).map(q=><g key={q.id} opacity={opacity(q.net)} onClick={()=>choose(q.net)} style={{cursor:'pointer'}}>
      <title>{q.id+' · '+q.net+' · '+p.mpn}</title>
      <rect x={q.x-q.w/2} y={h-q.y-q.h/2} width={q.w} height={q.h} rx={q.oval?Math.min(q.w,q.h)/2:.05} fill="#f4cd85" stroke={color(q.net)} strokeWidth=".06"/>
      <text x={q.x} y={h-q.y+.13} fontSize=".39" fill="#293846" textAnchor="middle">{q.id.split('.')[1]}</text>
     </g>)}
     <text x={label?.[0]??t.x} y={label?h-label[1]+.2:h-t.y-r.h/2+.02} textAnchor="middle" fontSize=".59" fontWeight="700" stroke="#0b3237" strokeWidth=".12" paintOrder="stroke" fill="#f0ffff">{p.ref}</text>
    </g>
  })}
 </svg>
}
export function PCBView(){
 const [index,setIndex]=useState(0),[view,setView]=useState('copper'),[net,setNet]=useState(''),[boxes,setBoxes]=useState(false)
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[seed,setSeed]=useState(0)
 const [custom,setCustom]=useState<{b:Board;r:Result}|null>(null)
 const worker=useRef<Worker|null>(null)
 useEffect(()=>()=>worker.current?.terminate(),[])
 const verified=archive[index],frozen=verified.plan as unknown as Result
 const original=frozen.handoff!.input as Board
 const b=custom?.b??original,r=custom?.r??frozen
 const active=view==='base'?r.original:r.runs.find(q=>q.seed===(view==='copper'?r.winner:seed||r.winner))??r.original
 const nets=Array.from(new Set(b.parts.flatMap(p=>p.pads.map(q=>q.net))))
 const stats=verified.stats
 const delta=(1-active.hpwl/r.original.hpwl)*100
 function reset(i:number){
   worker.current?.terminate();setBusy(false);setCustom(null);setError('');setIndex(i);setView('copper');setNet('');setSeed(0)
 }
 function run(block:boolean){
   const input=structuredClone(original)
   if(block)input.keepouts=[{...input.parts.find(p=>p.locked)!.pose,w:3,h:3}]
   setBusy(true);setError('')
   const fail=(s:string)=>{setError(s);setBusy(false);worker.current?.terminate()}
   try{
    const w=new Worker4();worker.current=w
    w.onerror=e=>fail(e.message||'计算线程启动失败')
    w.onmessage=e=>{
      w.terminate()
      if(e.data.error)return fail(e.data.error)
      const a=e.data.result as Result
      if(!block&&canonical(a)!==canonical(frozen))return fail('复算结果与归档不一致，已停止关联交付文件')
      setCustom(block?{b:input,r:a}:null);setBusy(false);setSeed(a.winner);setView('trial');setNet('')
      setError(block?'':'复算一致 · 已比对全部坐标、网络和试布路径')
    }
    w.postMessage(input)
   }catch(e){fail(String(e))}
 }
 return <div className="cp456">
 <header><div><small>COSTPILOT　/　04 — 06</small><h1>PCB 布局与布线</h1></div>
 <button onClick={()=>download('CostPilot-'+stats.name+'-S456.json',{input:b,solve:r,verified:custom?null:{...verified,plan:undefined},release:false})} disabled={busy}>导出核验 JSON ↓</button></header>
 <nav>{archive.map((v,i)=><button key={v.stats.name} aria-pressed={index===i} onClick={()=>reset(i)}>{title[i]} <small>{v.stats.layers}L</small></button>)}</nav>
 <div className="cp456-grid"><section>
 <div className="cp456-bar">
 {([['base','初始布局'],['trial','优化与试布'],['copper','布线结果']] as const).map(([k,label])=><button key={k} disabled={!!custom&&k==='copper'} aria-pressed={view===k} onClick={()=>{setView(k);setSeed(0)}}>{label}</button>)}
 <label><input type="checkbox" checked={boxes} onChange={e=>setBoxes(e.target.checked)}/> 器件边界</label></div>
 <div className="cp456-board"><Drawing b={b} item={active} view={view} verified={verified} net={net} choose={n=>setNet(n===net?'':n)} showBoxes={boxes}/>
 <div className="cp456-nets"><button aria-pressed={!net} onClick={()=>setNet('')}>全部</button>{nets.map(n=><button aria-pressed={net===n} onClick={()=>setNet(n===net?'':n)} key={n}><i style={{background:color(n)}}/>{n}</button>)}</div></div>
 <p>{index<2?'源自嘉立创 PCB 归档':'源自 555 原理图与封装 · 试验板框'}　·　{view==='copper'?'信号走线与过孔示意，省略铺铜面与内层。':view==='base'?'初始位置，已隐藏铜线。':'双层网格试布，虚线表示底层。'}</p>
 {net&&<p><b>{net}</b>　{b.parts.flatMap(p=>pins(p,active.layout[p.ref])).filter(q=>q.net===net).map(q=>q.id).join('　')}</p>}
 </section><aside>
 <small>04　布局评估</small>
 <div className="cp456-number">{mm(active.hpwl)} <span>mm</span> <b>{delta>=0?'↓':'↑'} {Math.abs(delta).toFixed(1)}%</b></div>
 <p>网络包围盒半周长总和（HPWL）<br/>初始 {mm(r.original.hpwl)} mm · 三次评分极差 / 中位数 {(r.spread*100).toFixed(1)}%</p>
 <div className="cp456-seeds">{r.runs.map(a=><button key={a.seed} aria-pressed={a.seed===active.seed} onClick={()=>{setSeed(a.seed);setView('trial')}}>种子 {a.seed}{a.seed===r.winner&&a.complete?' ✓':''}<strong>{a.trial?a.trial.routed+' / '+a.trial.total:'阻断'}</strong></button>)}</div>
 <p>按相邻焊盘连接任务统计。综合考虑线长、关键引脚距离、功能分组、试布和过孔。</p>
 {active.issues.length>0&&<div className="cp456-error">BLOCKED　{active.issues.join(' · ')}</div>}
 <div className="cp456-actions"><button disabled={busy} onClick={()=>run(false)}>{busy?'计算中…':'重新计算'}</button><button disabled={busy} onClick={()=>custom?reset(index):run(true)}>{custom?'恢复样本':'模拟禁布冲突'}</button></div>
 <p role="status">{error}</p>
 <hr/><small>05　布线　 /　06　交付</small>
 {custom?<p>冲突样本不关联制造数据。</p>:<>
 <h3>归档方案 · 种子 {r.winner}</h3>
 <div className="cp456-stats">{[['网络',stats.nets],['走线段',stats.segments],['过孔',stats.vias],['Gerber',stats.gerbers]].map(([k,v])=><div key={k}>{k}<strong>{v}</strong></div>)}</div>
 <p>实际走线总长 {mm(stats.mm)} mm · {stats.layers} 层<br/>KiCad 重开 DRC {stats.drc} · 未连接 {stats.unconnected}<br/>钻孔、BOM、贴片坐标与焊盘已核对</p>
 <div className="cp456-warn">{index===3?'四层验证板仅有 KiCad 文件。':'嘉立创导入、重铺与原生 DRC 待验。'}仅供软件核验。</div></>}
 </aside></div>
 <section className="cp456-info"><h3>器件位置 · 左下角原点 / mm</h3>
 <p>关键焊盘中心直线距离　{active.links.map(v=>v.from+' → '+v.to+'　'+mm(v.mm)).join('　·　')}</p>
 <div style={{overflowX:'auto'}}><table><thead><tr>{['位号','功能','型号','物料号','X','Y','旋转'].map(n=><th key={n}>{n}</th>)}</tr></thead>
 <tbody>{b.parts.map(p=><tr key={p.ref}><td>{p.ref} {p.locked?'· 固定':''}</td><td>{p.group}</td><td>{p.mpn}</td><td>{p.supplier}</td><td>{mm(active.layout[p.ref].x)}</td><td>{mm(active.layout[p.ref].y)}</td><td>{active.layout[p.ref].angle}°</td></tr>)}</tbody></table></div>
 </section>
 </div>
}
