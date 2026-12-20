import {comparePads,compareSchematic} from '../stage812/pads'
import {PadCheck,SheetCheck,type Extra} from '../stage812/Details'
import {useMemo,useRef,useState} from 'react'
import {loadBoard} from './read'
import {compareRoutes,report,mm,type Input} from './diff'

const color=['#fa885e','#35dbb4']
const names={ROUTES_MATCH:'走线与通孔一致',SAME_SPANS:'覆盖相同，分段或重复次数不同',ROUTE_DIFF:'走线、通孔或层序有差异'}
type Slot={label:string,busy?:boolean,error?:string,input?:Input}
function Result({a,b}:{a:Input,b:Input}){
 const [net,setNet]=useState(''),[layer,setLayer]=useState('')
 const d=useMemo(()=>compareRoutes(a.board,b.board),[a,b])
 const pads=useMemo(()=>comparePads(a.board.pads,b.board.pads),[a,b])
 const request=useRef(0)
 const [extra,setExtra]=useState<Extra>({})
 async function choose(file?:File){
  const token=++request.current
  if(!file){setExtra({});return}
  setExtra({busy:true})
  try{
   const data=await compareSchematic(file,b.board.pads)
   if(token===request.current)setExtra({data})
  }catch(e){if(token===request.current)setExtra({error:String(e).slice(0,140)})}
 }
 const decision=extra.busy?'READING':extra.error||extra.data?.status==='BLOCKED'||['BLOCKED','PAD_DIFF'].includes(pads.status)||d.status==='ROUTE_DIFF'?
  'BLOCKED':pads.status==='PREFIX_ONLY'||d.status==='SAME_SPANS'?'REVIEW':'COMPARED_FIELDS_MATCH'
 const arrays=[a.board,b.board],all=arrays.flatMap(q=>q.tracks)
 const points=[...all.flatMap(t=>[t.a,t.b]),...arrays.flatMap(q=>q.vias.map(v=>[v.x,v.y]))]
 const x=points.map(p=>p[0]),y=points.map(p=>p[1])
 const lo=(r:number[])=>r.reduce((a,b)=>Math.min(a,b)),hi=(r:number[])=>r.reduce((a,b)=>Math.max(a,b))
 const size=Math.max(hi(x)-lo(x),hi(y)-lo(y),10000),margin=size*.04
 const viewBox=[lo(x)-margin,lo(y)-margin,hi(x)-lo(x)+margin*2,hi(y)-lo(y)+margin*2].join(' ')
 const nets=[...new Set([...all.map(t=>t.net),...arrays.flatMap(q=>q.vias.map(v=>v.net))])].sort()
 const layers=[...new Set(arrays.flatMap(q=>q.layers))]
 const enabled=(v:{net:string,layer?:string})=>(!net||net===v.net)&&(!layer||!v.layer||v.layer===layer)
 const left=d.left,right=d.right
 const changes=[...[left,right].flatMap((rows,i)=>rows.map(t=>({side:i,net:t.net,layer:t.layer,
    desc:t.a.map(mm).join(', ')+' → '+t.b.map(mm).join(', ')+' · '+mm(t.w)+' mm'}))),
  ...[d.viaA,d.viaB].flatMap((rows,i)=>rows.map(v=>({side:i,net:v.net,layer:'',
    desc:'通孔 '+mm(v.x)+', '+mm(v.y)+' · Ø'+mm(v.d)+' / '+mm(v.hole)+' mm'})))]
 function save(){
  const output={...report(a,b,d),version:'S8.12',scope:'ROUTES_AND_NAMED_PADS',decision,pads,
   schematic:extra.data??(extra.error?{status:'BLOCKED',error:extra.error}:{status:'NOT_RUN'})}
  const url=URL.createObjectURL(new Blob([JSON.stringify(output,null,2)],{type:'application/json'}))
  const link=document.createElement('a');link.href=url;link.download='CostPilot_routes.json';link.click()
  setTimeout(()=>URL.revokeObjectURL(url),3000)
 }
 const paths=(rows:typeof all)=>rows.filter(enabled).map(t=>'M'+t.a.join(' ')+'L'+t.b.join(' ')).join('')
 return <>
  <div className="combined" data-decision={decision}><b>{{COMPARED_FIELDS_MATCH:'已对照字段一致',BLOCKED:'发现差异或证据不完整',READING:'正在读取',REVIEW:'需要复核'}[decision]}</b>　{decision}
   <button disabled={extra.busy} onClick={save}>导出走线 JSON</button></div>
  <PadCheck pads={pads}/>
  {b.board.format==='嘉立创'&&<SheetCheck extra={extra} choose={choose}/>}
  <div className="route-summary" data-state={d.status}><div><strong>{names[d.status]}</strong><br/>{d.status}</div>
   <span>仅 A　{left.length} 段 · {d.viaA.length} 孔</span><span>仅 B　{right.length} 段 · {d.viaB.length} 孔</span>
   </div>
  <div className="route-results">
   <div className="route-map">
    <div className="x-bar">
     <select aria-label="对照网络" value={net} onChange={e=>setNet(e.target.value)}><option value="">全部网络</option>{nets.map(n=><option key={n}>{n}</option>)}</select>
     <select aria-label="对照层" value={layer} onChange={e=>setLayer(e.target.value)}><option value="">全部铜层</option>{layers.map(n=><option key={n}>{n}</option>)}</select>
    </div>
    <svg role="img" aria-label="两份走线叠图" viewBox={viewBox} fill="none" strokeLinecap="round">
     <path d={paths(all)} stroke="#7e9ca7" strokeWidth={size*.0028}/>
     {[left,right].map((rows,i)=><path key={i} d={paths(rows)} stroke={color[i]} strokeWidth={size*(i?.005:.011)}/>)}
     {[...arrays.map(q=>q.vias),d.viaA,d.viaB].map((rows,i)=><g key={i} stroke={i<2?'#b6ced0':color[i-2]}>
      {rows.filter(enabled).map((v,j)=><circle key={j} cx={v.x} cy={v.y} r={i<2?size*.003:size*(i===2?.012:.007)} strokeWidth={size*(i<2?.001:.003)}/>)}</g>)}
    </svg>
    <div className="x-tools"><span><i style={{background:'#7e9ca7'}}/>底图</span><span><i style={{background:color[0]}}/>仅 A</span><span><i style={{background:color[1]}}/>仅 B</span><span>线宽仅供定位</span></div>
   </div>
   <div className="route-log">
    <h2>差异明细</h2>
    <p>同层同网同宽的重叠区间　A {d.overlapA.length} 处 · B {d.overlapB.length} 处</p>
    {!d.layersMatch&&<p>铜层数量或顺序不同，请核对叠层。</p>}
    {!changes.length&&<p>没有单侧独有的线段或通孔。</p>}
    {changes.slice(0,80).map((row,i)=><button key={i} onClick={()=>{setNet(row.net);setLayer(row.layer)}}>
     <b>{row.side?'B':'A'}　{row.net}　{row.layer}</b><br/>{row.desc}</button>)}
    {changes.length>80&&<p>仅列前 80 项，完整差异见 JSON。</p>}
    <p>坐标单位为 mm。点击差异定位到对应网络和图层。筛选仅影响图示。</p>
   </div>
  </div>
 </>
}
export function Routes(){
 const [slots,update]=useState<Slot[]>([{label:'A'},{label:'B'}])
 const seq=useRef([0,0])
 function set(i:number,value:Partial<Slot>){update(rows=>rows.map((r,j)=>j===i?{label:r.label,...value}:r))}
 async function select(file:File,i:number){
  const job=++seq.current[i]
  set(i,{busy:true})
  try{
   const input=await loadBoard(file)
   if(seq.current[i]===job)set(i,{input})
  }catch(e){
   if(seq.current[i]===job)set(i,{error:e instanceof SyntaxError?'文件格式无法解析':String(e).slice(0,140)})
  }
 }
 const [a,b]=slots.map(v=>v.input)
 return <section className="route-panel">
  <div className="x-bar"><div><small>本机解析　 /　只读</small><h2>比较 PCB 走线与焊盘</h2></div>
   <button onClick={()=>{seq.current[0]++;seq.current[1]++;set(0,{});set(1,{})}}>清空文件</button></div>
  <p>可选同格式的两个版本，或跨格式比较。支持 KiCad 10 的 .kicad_pcb、单板 .zip 和嘉立创专业版的 .epro2、.epru。文件只在本机读取。</p>
  <div className="cp-files">{slots.map(({label,input,error,busy},i)=><label key={label}>
   <b>{label}　{input?.name??(busy?'读取中…':'选择工程')}</b>
   {error?<span role="alert">BLOCKED　{error}</span>:input?<span>{input.board.format} · {input.board.layers.length} 层 · {input.board.tracks.length} 段 · {input.board.vias.length} 孔</span>:<span>单文件与解压后板文件各限 18 MiB</span>}
   <input aria-label={'走线文件 '+label} type="file" accept=".kicad_pcb,.zip,.epro2,.epru" onChange={e=>{
    const f=e.target.files?.[0];e.target.value='';if(f)void select(f,i)
   }}/></label>)}</div>
  {a&&b&&<Result key={a.hash+b.hash} a={a} b={b}/>}
  <p>仅比较 2 / 4 / 6 层的水平、垂直、45° 直线和普通通孔。按物理层序、网名、坐标、线宽及孔径对照。精度 0.0001 mm，Y 向下，不自动对齐原点。KiCad 单页网名去除起始斜杠。焊盘按位号及编号逐字比较网名，前缀差异需复核。若 B 为嘉立创工程，可附加对应原理图 .enet。仅核对所列字段，不检查焊盘位置、铜区、板框、实际连通或 DRC。</p>
 </section>
}
