import {useState} from 'react'
import {Board,type Geometry} from './Board'
import {Sheet,type Drawing} from './Sheet18'
import {fingerprint} from './review24'
import type {Snapshot} from './receipt21'
import {split26} from './split26'
import {yuan,type Ledger} from './lot18'

type Save=(name:string,b:Blob)=>void
type Row={ref:string,value:string,pads:Record<string,string>,flags:string[]}
type Inventory={sha256:string,parts:number,pages:number,layers:number,pads:number,nets:Record<string,number>,missingPCB:string[],rows:Row[]}
type Layout={sha256:string,file:string,archive:string,diagram:Drawing,parameters:{width:number,height:number},geometry:Geometry,layout27:{positions:Geometry['silks'],shifted:string[],silks:number}}
async function local(op:string,archive:string){
 if(!['localhost','127.0.0.1'].includes(location.hostname))throw Error('请使用本机工作台。')
 const res=await fetch('/api/studio/reopen',{method:'POST',headers:{'Content-Type':'application/json','X-CostPilot':'s9'},body:JSON.stringify({op,archive})})
 const r=await res.json()
 if(r.reason==='ALREADY_STYLED')throw Error('当前副本已完成通道排版。')
 if(!res.ok||r.release!==false||r.status==='BLOCKED')throw Error(op==='inventory'?'无法读取。需单 PCB、含原理图的受支持 EPRO2 记录。':'无法安全排版，原工程保持不变。')
 return r
}
export function Inventory25({save,locked}:{save:Save,locked:boolean}){
 const [result,set]=useState<Inventory>(),[busy,wait]=useState(false),[filter,search]=useState(''),[error,warn]=useState('')
 async function open(f:File){
  set(undefined);wait(true);warn('');search('')
  try{
   if(!f.name.toLowerCase().endsWith('.epro2')||!f.size||f.size>800000)throw Error('请选择 800 KB 以内的 .epro2。')
   const bytes=await f.arrayBuffer()
   let s=''
   for(let i=0;i<bytes.byteLength;i+=16384)s+=String.fromCharCode(...new Uint8Array(bytes.slice(i,i+16384)))
   const r=await local('inventory',btoa(s))
   if(!r.readOnly||'sha256:'+r.sha256!==await fingerprint(bytes))throw Error('原件摘要不匹配。')
   set(r)
  }catch(e){warn(e instanceof Error?e.message:'未能读取此文件。')}finally{wait(false)}
 }
 const rows=result?.rows.filter(x=>[x.ref,x.value,...Object.values(x.pads)].some(t=>t.toLowerCase().includes(filter.trim().toLowerCase())))
 return <details className="cp25"><summary>只读检查其他嘉立创工程</summary>
  <p>按位号比较两图属性，查看 PCB 焊盘网络。只读，不判断电气连通性。单 PCB，最大 800 KB。</p>
  <input aria-label="只读检查 EPRO2" type="file" accept=".epro2" disabled={locked||busy} onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void open(f)}}/>
  {error&&<p role="alert">{error}</p>}
  {result&&<><p>{result.pages} 页 · {result.layers} 层 · {result.parts} 件 · {result.pads} 条焊盘记录 · {Object.keys(result.nets).length} 个有名网络</p>
   <p>待查 {result.rows.filter(x=>x.flags.length).length} 件　PCB 缺位号 {result.missingPCB.join('、')||'无'}</p>
   <input aria-label="查找位号、型号或网络" value={filter} placeholder="查找位号、型号或网络" onChange={e=>search(e.target.value)}/>
   <div className="cp25-list">{rows?.map(x=><details key={x.ref}><summary>{x.ref}　{x.value} {x.flags.length?'· 待查':''}</summary>
    <strong>{x.flags.join('、')}</strong><p>{Object.entries(x.pads).map(([pin,name])=>pin+' → '+(name||'未分配')).join('　')}</p></details>)}
    {!rows?.length&&<p>无匹配项</p>}</div>
   <button onClick={()=>save('CP25_'+result.sha256.slice(0,10)+'.json',new Blob([JSON.stringify(result,null,2)]))}>导出只读检查记录</button></>}
 </details>
}
export function Layout27({project,locked,save}:{project:Snapshot,locked:boolean,save:Save}){
 const [view,set]=useState<Layout>(),[busy,wait]=useState(false),[error,warn]=useState('')
 async function make(){
  wait(true);warn('');set(undefined)
  try{
   const r=await local('polish',project.archive)
   const bytes=Uint8Array.from(atob(r.archive),c=>c.charCodeAt(0))
   if(r.origin.sha256!==project.sha256||await fingerprint(bytes.buffer)!=='sha256:'+r.sha256||r.quality.decision!=='GEOMETRY_OK'||r.nativeDRC!=='NOT_RUN')throw Error('未通过排版副本核验。')
   set(r)
  }catch(e){warn(e instanceof Error?e.message:'未生成副本。')}finally{wait(false)}
 }
 return <section className="cp25"><h4>通道排版与 PCB 丝印</h4>
   <p>标出每一路对应的电阻与电容，放大分区标题与位号。仅生成新副本。</p>
   <button disabled={locked||busy} onClick={()=>void make()}>{busy?'正在核对两图…':'生成易读副本'}</button>
   {error&&<p role="alert">{error}</p>}
   {view&&<><p>8 路已标注 · {view.layout27.silks} 个位号放大至 0.9 mm · 避让过孔 {view.layout27.shifted.join('、')||'无'}</p>
   <Sheet d={view.diagram}/>
   <details><summary>查看新丝印位置及走线</summary>
   <div className="ac-viewport"><div style={{minWidth:960}}>
   <Board geometry={{...view.geometry,silks:view.layout27.positions}} width={view.parameters.width} height={view.parameters.height}/></div></div>
   <small>按工程坐标显示位号、走线和过孔。焊盘与覆铜请在嘉立创核对。</small></details><p>下载后重新导入可继续编辑。原生重铺与 DRC 待测。</p>
   <button disabled={locked} onClick={()=>save(view.file,new Blob([Uint8Array.from(atob(view.archive),c=>c.charCodeAt(0))]))}>下载易读副本 .epro2</button></>}
 </section>
}
export function Split26({project,book,hashes,save}:{project:Snapshot,book:Ledger,hashes:string[],save:Save}){
 let r:ReturnType<typeof split26>
 try{r=split26(project,book,hashes)}catch{return <p>请核实报价与 BOM 后重新计算。</p>}
 const out=r
 return <section className="cp25"><h4>同一 BOM · 允许同料分单</h4>
  {r.status==='INCOMPLETE'?<p>{r.reason}，暂不计算。</p>:<>
  <p>{r.mode==='DEMO'?'模拟':'录入待核实'} · 含运费合计 <b>¥{yuan(r.total)}</b> · 运费 ¥{yuan(r.freight)}</p>
  <p>{r.difference===null?'整组方案不可行，仅分单可满足。':'相对整组方案价差 ¥'+yuan(r.difference)}　不计为已验证节省。</p>
  <details><summary>查看两家各买多少</summary>{r.picks.map(p=><p key={p.index}>{book.groups[p.index].refs.join(' / ')}　需 {book.groups[p.index].required}　A × {p.a}　B × {p.b}　含行费 ¥{yuan(p.material+p.fees)}</p>)}</details>
  <button onClick={()=>save('CP26_'+project.sha256.slice(0,10)+'.json',new Blob([JSON.stringify({result:out,book},null,2)]))}>导出同料分单核算</button></>}
 </section>
}
