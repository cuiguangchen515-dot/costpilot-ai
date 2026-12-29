import {Layout27,Split26} from './Tools27'
import {Sheet,type Drawing} from './Sheet18'
import {useState} from 'react'
import {Board,type Geometry} from './Board'
import type {Readback} from './Materials'
import {ledger,compare,yuan,type Ledger} from './lot18'
import './acquisition18.css'
import {capture24,evidence24,fingerprint,response24,type Origin} from './review24'
import {simulation,calculate,delta,type Snapshot,type Quote} from './receipt21'

type Rows=Readback['rows']
type Save=(name:string,blob:Blob)=>void
type Target='ADC'|'NODE'
type Copy={quality:{score:number},file:string,sha256:string,archive:string,study:{
 target:Target,params:{width:number,height:number,layers:number},diagram:Drawing,geometry:Geometry,materials:Rows,
 sheet:{pins:number,groups:string[]},filters:{channel:string,ref:string,nominal:string,supplier:string,hz:number}[]}}
type Result=ReturnType<typeof compare>
function Plans({project,initial,version,source,save,locked,origin}:{origin?:Origin,project:Snapshot,initial?:Snapshot,version:number,source:string,save:Save,locked:boolean}){
 const {rows,sha256:digest}=project
 const [hashes,files]=useState<string[]>([])
 async function link(list:File[]){
  read(true);show('')
  try{
   if(list.length>64||list.some(f=>!f.size||f.size>16000000)||list.reduce((sum,f)=>sum+f.size,0)>64000000)throw Error('每份限 16 MB，总计不超过 64 份、64 MB。')
   const found=[]
   for(const f of list)found.push(await fingerprint(await f.arrayBuffer()))
   files([...new Set(found)])
  }catch{files([]);show('文件读取失败，请核对凭证大小。')}finally{read(false)}
 }
 const [prior,remember]=useState<Quote>()
 const [pair,setPair]=useState<ReturnType<typeof delta>>()
 function clear(){remember(undefined);setPair(undefined);set(undefined);show('')}
 async function receipt(){
  if(!run)return
  read(true);show('')
  try{
   const data=await capture24(project,run,source,version,prior&&initial?{project:initial,run:prior}:undefined,origin,hashes)
   download('CP24_record',data)
  }catch{show('工程或报价核对未通过，已停止导出。')}finally{read(false)}
 }
 async function baseline(file:File){
  if(!run||!initial)return
  read(true);show('');remember(undefined);setPair(undefined)
  try{
   if(file.size>262144)throw Error('报价文件限 256 KB。')
   const book=JSON.parse((await file.text()).replace(/^\uFEFF/,'')) as Ledger
   const old=calculate(initial,book)
   setPair(delta(old,run));remember(old)
  }catch(e){show(e instanceof Error&&!(e instanceof SyntaxError)&&!(e instanceof TypeError)?e.message:'V0 文件格式有误。')}
  finally{read(false)}
 }
 const [n,setN]=useState('3'),[err,show]=useState(''),[run,set]=useState<{book:Ledger,result:Result}>()
 const [reading,read]=useState(false)
 const ok=/^[1-9]\d{0,3}$/.test(n)
 const base=ledger(rows,digest,Number(n))
 const result=run?.result
 const response=pair&&prior&&initial?response24(initial.rows,project.rows):undefined
 const proofs=run?.book.mode==='INPUT'?evidence24(prior?[run.book,prior.book]:[run.book],hashes):undefined
 const disabled=locked||reading||!ok
 function download(prefix:string,data:unknown){
  save(prefix+'_'+digest.slice(0,10)+'_'+n+'.json',new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
 }
 function test(){
  clear()
  const current=simulation(project,Number(n),initial)
  set(current)
  if(initial){
   const old=simulation(initial,Number(n))
   remember(old);setPair(delta(old,current))
  }
 }
 async function load(file:File){
  clear();read(true)
  try{
   if(file.size>262144)throw Error('报价文件限 256 KB。')
   const book=JSON.parse((await file.text()).replace(/^\uFEFF/,'')) as Ledger
   set({book,result:compare(base,book)})
  }catch(e){show(e instanceof Error&&!(e instanceof SyntaxError)&&!(e instanceof TypeError)?e.message:'格式有误，请使用本工程的 JSON 模板。')}
  finally{read(false)}
 }
 const amount=(v:number|null)=>v===null?'无可比结果':'¥'+yuan(v)
 return <section className="ac-cost">
  <h4>同一 BOM · 双渠道比价</h4>
  <p>仅计含税物料、每行附加费和各渠道一次运费。每组物料整组分配，按起订量和包装取整。</p>
  <div className="ac-row"><label>比价套数 <input aria-label="比价套数" value={n} inputMode="numeric" disabled={locked||reading} onChange={e=>{setN(e.target.value);clear()}}/></label>
   <span>{rows.length} 件 · {base.groups.length} 组</span></div>
  {!ok&&<p className="cp-warn">请输入 1 到 9999 的整数。</p>}
  <p>未绑定 {base.mappings.length} 组。缺少型号与凭证时，真实报价合计留空。</p>
  <div className="ac-row"><button disabled={disabled} onClick={()=>download('CP18_input',base)}>导出报价模板</button>
  <button disabled={disabled} onClick={test}>{initial?'模拟拆单并与 V0 对照':'模拟拆单'}</button></div>
  <details><summary>如何填写与导入报价</summary><p>保留工程摘要、套数和分组顺序。mappings 中填写待核对的 mpn 和凭证编号 proof，不改变工程料号。两个 vendors 按相同日期和交付条件填报，taxIncluded 设为 true。</p>
   <p>prices 按组填写单价 unit、行附加费 fee、起订量 moq、包装倍数 pack、库存 stock 及含端点的 from 至 to 适用数量。freight 为渠道总运费。金额用人民币字符串，最多四位小数。只使用本地文件，不上传。</p></details>
  <details className="cp24-files"><summary>关联报价凭证 · 仅计算文件摘要</summary>
   <p>选择报价单和型号对照文件，将下列完整摘要填入模板的 evidence 或 proof。凭证原件不上载，请自行保留。</p>
   <input aria-label="选择本地报价凭证" type="file" multiple disabled={locked||reading} onChange={e=>{const list=Array.from(e.target.files||[]);e.target.value='';if(list.length)void link(list)}}/>
   {hashes.map((h,i)=><p key={h}>文件 {i+1}　<code>{h}</code></p>)}
   {!!hashes.length&&<button disabled={locked||reading} onClick={()=>files([])}>清除文件摘要</button>}
  </details>
  <label>导入报价 JSON<input type="file" accept=".json" disabled={disabled} onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void load(f)}}/></label>
  {err&&<p role="alert" className="cp-warn">{err}</p>}
  {result&&<div aria-live="polite" className="ac-result">
   <strong>{result.mode==='DEMO'?'模拟单价 · 非真实报价':'本地录入 · 凭证及适配待人工复核'}</strong>
   {result.status==='INCOMPLETE'?<p>INCOMPLETE　未核定 {result.unresolved.join('、')||'无'}　无可用报价 {result.unavailable.join('、')||'无'}。未计算整板差额。</p>:
    <><p>全选 A　{amount(result.channelA)}<br/>全选 B　{amount(result.channelB)}</p>
    <strong>{result.mask===3?'拆单':result.mask===1?'仅选 A':'仅选 B'}　{amount(result.total)}</strong>
    <p>含运费 {amount(result.freight)}，较低单渠道与此方案之差 {amount(result.difference)}。</p>
    <details><summary>逐组查看用量和金额</summary>{result.picks.map(p=>{
     const g=base.groups[p.index]
     return <p key={p.index}>{g.refs.join(' / ')}　{g.nominal}　{p.channel}　需 {g.required} · 计 {p.buy}　{amount(p.amount)}</p>
    })}</details></>}
   {run&&<Split26 project={project} book={run.book} hashes={hashes} save={save}/>}
   {response&&<div className="cp24-function"><b>{response.changed.length?'截止频率变化，不能认定同功能降本':'标称截止频率相同，仍需复核电气等效'}</b>
    {response.changed.map(x=><p key={x.channel}>{x.channel}　{x.fromHz} → {x.toHz} Hz</p>)}
    <small>变更位号　{response.changedParts.join('、')||'无'}</small></div>}
   {proofs&&<p>凭证关联 {proofs.linked.length} 份 · {proofs.missing.length?'缺少 '+proofs.missing.join('、'):'文件摘要已匹配，内容待人工核实'}</p>}
   <p>同条件实价未核实，不作下单或实际降本依据。</p>
   {initial&&run?.book.mode==='INPUT'&&result.status!=='INCOMPLETE'&&<label>导入同条件的 V0 已填报价 JSON
    <input type="file" accept=".json" disabled={disabled} onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void baseline(f)}}/></label>}
   {pair&&<div className="cp21-pair"><b>{pair.mode==='DEMO'?'模拟对照':'同条件录入对照 · 待复核'}</b>
    <p>V0　{amount(pair.before)}　→　V{version}　{amount(pair.after)}</p>
    <p>{pair.change===0?'总额不变':(pair.change>0?'增加 ':'减少 ')+amount(Math.abs(pair.change))} · 含运费</p>
    <small>仅对照物料成本。电容改变会影响截止频率，未验证电气等效。</small></div>}
   <button onClick={()=>void receipt()} disabled={disabled}>保存工程与报价记录</button>
   <p>单个 JSON 包含当前工程原件、BOM、报价和计算结果。完成对照时同时保存 V0。记录可能包含私有报价，请留在本地。</p>
   <button onClick={()=>download('CP18_'+result.mode,run)} disabled={disabled}>仅导出比价明细</button>
  </div>}
 </section>
}

export function Acquisition({family,rows,sha,save,make,locked,main,original,version=0,diagram,fill,origin}:{origin?:Origin,main?:Snapshot,original?:Snapshot,version?:number,diagram?:Drawing,fill?:(s:string)=>void,family:string,rows:Rows,sha:string,save:Save,locked:boolean,make:(target:Target)=>Promise<Copy|undefined>}){
 const [copy,set]=useState<Copy>()
 const x=copy?.study
 async function create(target:Target){set(undefined);set(await make(target))}
 return <section className="ac18">
  {family!=='RC'&&<>
   {diagram&&<><h3>主工程 · V{version} · 四区原理图</h3>
    <Sheet d={diagram}/>
    {main&&<Layout27 project={main} locked={locked} save={save}/>}
    <button disabled={locked} onClick={()=>fill?.('把 CH1、CH3 的截止频率调到 10.6 kHz，误差不超过 1%')}>按目标截止频率修改</button>
    <button disabled={locked} onClick={()=>fill?.('把 CH0、CH2 和 CH4 的滤波电容改为 15 nF，同时 CH7 电容换成 0603B103K500NT')}>填入多通道修改示例</button>
    <p>提交指令后先预览，再确认。修改时保留走线与焊盘。</p></>}
   <h3>八路采集 · 评审副本</h3>
   <p>继承当前八路滤波设置，分别排布功能区与通道。副本不覆盖当前版本。</p>
   <button disabled={locked} onClick={()=>create(family as Target)}>生成分区排版副本</button>
   {family==='ADC'&&<button disabled={locked} onClick={()=>create('NODE')}>保留八路参数，扩成同层采集节点</button>}
   {family==='ADC'&&<p>扩展改用 74 × 54 mm 节点模板，接口及板框会变化。仅迁移八路滤波配置。</p>}
   {copy&&x&&<div className="ac-copy">
    <strong>{x.target}{x.params.layers} · {x.params.width} × {x.params.height} mm</strong>
    <p>已核对 {x.sheet.pins} 个引脚连接点 · 副本评分 {copy.quality.score} · 原生 DRC 待测</p>
    <details><summary>四区与通道回读</summary>{x.sheet.groups.map(g=><p key={g}>{g}</p>)}
    {x.filters.map(r=><p key={r.ref}>{r.channel}　{r.ref}　{r.nominal}　{r.supplier||'未绑定'}　{r.hz} Hz</p>)}</details>
    <Sheet d={x.diagram}/>
    <Board geometry={x.geometry} width={x.params.width} height={x.params.height}/>
    <div className="ac-row"><button disabled={locked} onClick={()=>save(copy.file,new Blob([Uint8Array.from(atob(copy.archive),c=>c.charCodeAt(0))]))}>下载副本 .epro2</button>
    <button disabled={locked} onClick={()=>set(undefined)}>返回原件比价</button></div>
   </div>}
  </>}
  <p className="ac-id">比价对象　{copy?'评审副本':'当前工程'} · {(copy?.sha256||sha).slice(0,12)}</p>
  {family==='RC'&&<p className="cp-warn">J1 / J2 料号仍待核实。仅按间距不能确认焊盘适配，禁止据此采购。</p>}
  {main&&<Plans origin={copy?undefined:origin} key={copy?.sha256||sha} version={version} source={sha}
    project={copy&&x?{file:copy.file,sha256:copy.sha256,archive:copy.archive,rows:x.materials}:{...main,rows}}
    initial={!copy&&original&&original.sha256!==sha?original:undefined} save={save} locked={locked}/>}
 </section>
}
