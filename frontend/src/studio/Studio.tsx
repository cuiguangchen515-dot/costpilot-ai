import {CustomBoard} from './CustomBoard'
import {Planner} from './Planner'
import {Intake} from './Intake'
import {Guide81} from './Guide81'
import {Active60} from './Active60'
import {Mixed33} from './Mixed33'
import {Bank30} from './Bank30'
import {Acquisition} from './Acquisition18'
import type {Readback} from './Materials'
import {PartsLibrary,EditThread,Versions,CostDecision,type Decision,type Journal} from './Desk15'
import type {Preview} from './Editor'
import {Reprice,type Repriced} from './Reprice'
import './reprice.css'
import {useEffect,useRef,useState} from 'react'
import {Board, type Geometry} from './Board'
import {RcSheet} from './RcSheet'
import {Editor, type Revision} from './Editor'
import {Quality, type Grade} from './Quality'
import './studio.css'

type Fields=Record<string,string|number>
type Span={quote:string,turn:number,start:number,end:number}
type Turn={status:string,reason?:string,question?:string,parameters?:Fields,observed?:Fields,missing?:string[],
  evidence?:Record<string,Span[]>,attempts?:{code:string}[],provider:string,model:string,revision:number}
type Project={origin?:import('./review24').Origin,diagram?:import('./Sheet18').Drawing,materialRows:Readback['rows'],quality:Grade,file:string,archive:string,sha256:string,geometry:Geometry,counts:Record<string,number>,status:string}
type Quote=Repriced|{demo:boolean,status:string,priceSource?:string,priceAsOf?:string,reason?:string,count:number,
  rows?:{tier:string,width:number,height:number,missing:number,unboundRefs:string[],totalCNY:string|null,block:string[],items:{mpn:string,quantity:number,refs:string[]}[]}[]}
type Catalog={bankOnly?:boolean,live:boolean,units:Record<string,string>,circuits:{id:string,label:string,profiles:Fields[],quote:boolean,limits:string}[]}
const samples=[
  ['四层 ADC 采集板','编辑八路并扩展为采集节点','四层 MCP3008 八路 ADC，3.3 V 供电，48×38 mm。','M3 6h18M3 12h18M3 18h18M8 3v18M16 3v18'],
  ['LDO 稳压板','分两轮补全电流','LDO，3.3 V 转 1.8 V，板子 32×20 mm，电流还没定。','M13 2 5 13h6l-1 9 9-12h-6z'],
  ['RC 低通滤波','识别频率和尺寸','做一阶 RC 低通，截止频率 1.06 kHz，尺寸 27 x 16 mm。','M2 12h4l3-9 5 18 3-9h5'],
  ['六层采集节点','八路滤波可分组修改','要六层采集节点，ATtiny84A + MCP3008 + LM75B + 24LC32A + PCA9536，3.3 V 供电，74×54 mm。','M4 5h16v14H4zM8 9h8v6H8z'],
  ['四层 I²C 扩展板','核对三个模块','做一块四层 I2C 扩展板，LM75B 温度传感器、24LC32A 存储和 PCA9536 扩展，供电 3.3 V，48×32 mm。','m2 7 10-5 10 5-10 5z M2 12l10 5 10-5M2 17l10 5 10-5']
]
const answers:Record<string,string>={
  VALID:'参数已校验。请核对原文依据，再生成评审工程或查看物料估算。',
  UNSUPPORTED:'当前参考电路不支持这组要求，未生成工程。请查看能力清单后新建对话。',
  PROVIDER_ERROR:'模型调用失败，已停止。请导出本轮记录，检查本机网络和配置。',
  SCHEMA_ERROR:'模型连续三次未通过格式校验。已停止，无工程输出。'
}
const errors:Record<string,string>={
  UNSUPPORTED_IMPORT:'无法确认模板、网络或布局完全匹配。请使用受支持的四层或六层八路工程。',
  SESSION_EXPIRED:'会话已过期，请新建对话。', STALE_REVISION:'当前版本已失效，请新建对话。',
  LIVE_DISABLED:'未启用 DeepSeek，或本地授权配置不完整。',BUSY:'另一项操作正在处理，请稍后再试。',
  INPUT_REJECTED:'输入包含敏感字段或格式不正确，请删除密钥等信息。',
  TURN_LIMIT:'本轮已达 12 条消息上限，请新建对话。',ALREADY_GENERATED:'本轮已生成，请下载已有文件或新建对话。',
  INVALID_PRICE_BOOK:'本地价格文件不可用。',LOCAL_ONLY:'请从本机地址访问工作台。'
}
function Icon({path,size=18}:{path:string,size?:number}){
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={path}/></svg>
}
function save(name:string,b:Blob){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(b);a.download=name;a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
import {Inventory25} from './Tools27'
async function api(payload:object,endpoint='/api/studio'){
  const res=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json','X-CostPilot':'s9'},body:JSON.stringify(payload)})
  const r=await res.json()
  if(!res.ok||r.release!==false||r.status==='BLOCKED')throw Error(('op' in payload&&(payload.op==='dialog72'||payload.op==='compare78')?r.reason:errors[r.reason])||r.reason||'服务不可用')
  return r
}
function Estimate({q}:{q:Quote}){
  if("editQuote" in q)return <Reprice value={q}/>
  return <div className="cp-quote"><strong>{q.demo?"模拟单价 · ":""}方案差异 · {q.count} 套</strong>
    <div className="cp-small">{q.status} · {q.status==='ESTIMATED'?'物料估算':q.rows?.length?'价格未齐，全额留空':q.reason==='NO_COST_TIERS'?'该电路族尚无三档估算':'无法核算，请检查 Node.js 与价格表'}</div>
    {q.rows?.find(x=>x.tier==='standard')?.unboundRefs?.length ? <p className="cp-warn">均衡版待绑定料号 · {q.rows.find(x=>x.tier==='standard')?.unboundRefs.join('、')}。{q.demo?'演示金额含占位单价。':'绑定前不计算完整总额。'}</p>:null}
    {q.rows?.map(x=><details key={x.tier}><summary>{({direct:'精简',standard:'均衡',guard:'增强'} as Record<string,string>)[x.tier]} · {x.width}×{x.height} mm <b>{x.totalCNY==null?'缺 '+x.missing+' 项':'¥ '+x.totalCNY}</b></summary>
      {x.items.map((i,j)=><div key={j}>{i.refs.join('、')} · {i.mpn} × {i.quantity}</div>)}
      {x.block.length>0&&<p>{x.block.join(' · ')}</p>}</details>)}
    <small>来源 {q.priceSource==='NONE'||!q.priceSource?'未提供':q.priceSource} · {q.priceAsOf==='UNKNOWN'||!q.priceAsOf?'日期未知':q.priceAsOf} · 时效未核验。仅估算物料，不含制板、装配、运输。禁止据此下单。</small></div>
}
export default function Studio({integrated=false}:{integrated?:boolean}){
  const [mode,setMode]=useState('intake')
  const [brief,setBrief]=useState<any>()
  const bank=mode!=='classic'
  const [catalog,setCatalog]=useState<Catalog>()
  const [turns,setTurns]=useState<{text:string,r:Turn}[]>([])
  const [session,setSession]=useState(''), [draft,write]=useState(''), [busy,setBusy]=useState(''), [err,warn]=useState('')
  const [demo,demoMode]=useState(false)
  const [live,setLive]=useState(false),[consent,agree]=useState(false)
  const [project,attach]=useState<Project>(),[quote,estimate]=useState<Quote>(),[count,quantity]=useState('')
  const help=useRef<HTMLDialogElement>(null), input=useRef<HTMLTextAreaElement>(null), scroll=useRef<HTMLDivElement>(null)
  const [view,setView]=useState<Revision>()
  const [journal,log]=useState<Journal>([])
  const [proposal,stage]=useState<Preview>()
  const [assessment,assess]=useState<Decision>()
  const [tier,choose]=useState('standard')
  const [copies,record]=useState<object[]>([])
  const edited=!!view?.history.length
  const last=turns[turns.length-1]?.r
  const data=last?.parameters||last?.observed||{}
  const valid=last?.status==='VALID'
  const ready=valid&&!busy&&!draft.trim()
  const dirty=!!draft.trim()
  const frozen=!!busy||!catalog
  const downloadable=useRef<Blob>()
  const askReady=dirty&&!frozen&&(!!project||!live||consent)
  const [selection,pick]=useState('LDO')
  const spec=catalog?.circuits.find(x=>x.id===selection)
  function connect(){warn('');api({op:'catalog'}).then(setCatalog).catch(()=>warn('未连接本地服务，请启动后重试。'))}
  useEffect(connect,[])
  useEffect(()=>{if(scroll.current)scroll.current.scrollTop=turns.length?scroll.current.scrollHeight:0},[turns,busy,journal,proposal])
  async function reprice(current:Revision){
    estimate(undefined)
    const r=await api({op:'reprice',session,revision:turns.length,count:Number(count),demo,
      version:current.version,sha256:current.sha256})
    if(!r.editQuote||r.editQuote.version!==current.version||r.editQuote.sha256!==current.sha256||
      r.editQuote.baseSha256!==project?.sha256||r.count!==Number(count)||r.demo!==demo)
      throw Error('本次核价未通过版本或价格校验。请检查价格表后重试。')
    estimate(r)
  }
  function fill(text:string){
    write(text);stage(undefined);warn('');input.current?.focus()
  }
  function resetExtras(){log([]);stage(undefined);assess(undefined);choose('standard');record([])}
  function say(text:string,answer:string){log(rows=>[...rows.slice(-59),{text,answer}])}
  async function inspectCost(){
    if(!project||dirty||busy)return
    setBusy('assess');warn('');assess(undefined);choose('standard')
    try{
      const current=view||project
      const r=await api({op:'assess',session,revision:turns.length,count:Number(count),demo,
        version:view?.version||0,sha256:current.sha256})
      if(r.status!=='ASSESSMENT'||r.version!==(view?.version||0)||r.sha256!==current.sha256||r.count!==Number(count)||r.demo!==demo||
         r.verifiedSavingsCNY!==null||r.allowPurchase!==false)throw Error()
      assess(r)
    }catch{warn('方案校验未通过，当前工程未变。')}finally{setBusy('')}
  }
  async function reopen(file:File){
    if(busy||session||project||dirty||live)return
    setBusy('reopen');warn('')
    try{
      if(!['localhost','127.0.0.1'].includes(location.hostname))throw Error('请在本机工作台导入工程。')
      if(!file.size||file.size>800000||!file.name.toLowerCase().endsWith('.epro2'))throw Error('仅支持 800 KB 以内的 .epro2。')
      const bytes=new Uint8Array(await file.arrayBuffer())
      let binary=''
      for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384))
      const raw=await api({op:'reopen',archive:btoa(binary)},'/api/studio/reopen')
      const {session:id,...result}=raw
      const digest=async(b:Uint8Array<ArrayBuffer>)=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b)),x=>x.toString(16).padStart(2,'0')).join('')
      const copy=Uint8Array.from(atob(result.archive),c=>c.charCodeAt(0))
      if(!id||result.origin?.sha256!==await digest(bytes)||result.sha256!==await digest(copy)||
        result.quality.sha256!==result.sha256||result.quality.decision!=='GEOMETRY_OK'||result.nativeDRC!=='NOT_RUN')throw Error('来源或副本摘要校验失败。')
      downloadable.current=new Blob([copy],{type:'application/octet-stream'})
      setSession(id);attach(result);setTurns([{text:'继续编辑 '+result.origin.profile+' 原生工程',r:{
        status:'VALID',parameters:result.parameters,revision:1,provider:'mock',model:'本机工程回读',
        question:'原件保持不变。已创建 V0 编辑副本，导出后请在嘉立创重新铺铜并运行 DRC。'}}])
    }catch(e){warn(e instanceof Error&&e.message.length<100?e.message:'工程导入失败，原文件未改动。')}
    finally{setBusy('')}
  }
  async function follow(){
    const text=draft.trim()
    if(!text||busy||!project)return
    if(text.length>96||/sk-|密钥|密码|api[ _-]?key|bearer|authorization|github_pat_|gh[pousr]_/i.test(text)){
      warn('请输入 96 字内的位号或通道指令，不要包含凭据。');return
    }
    setBusy('preview');stage(undefined);warn('')
    try{
      const response=await api({op:'preview',session,revision:turns.length,version:view?.version||0,text})
      if(response.status==='PREVIEW'){
        if(response.plan.source!==(view||project).sha256||!response.ticket)throw Error()
        say(text,'已检查变更。请核对以下预览。');stage(response);write('')
      }else{
        say(text,response.question||response.reason||'未应用修改。')
        input.current?.focus()
      }
    }catch{warn('无法预览，请核对当前工程和会话。')}finally{setBusy('')}
  }
  async function confirm(){
    if(!proposal||dirty||busy)return
    stage(undefined)
    await edit('apply',{version:view?.version||0,ticket:proposal.ticket})
  }
  async function act(op:string){
    if(busy)return
    if(op==='ask'&&project){await follow();return}
    setBusy(op);warn('')
    try{
      if((op==='demo'||op==='quote')&&view&&view.version>0){
        await reprice(view)
        return
      }
      if(op==='reset'){
        if(session)await api({op,session,revision:turns.length}).catch(()=>{})
        resetExtras();setTurns([]);setSession('');write('');attach(undefined);estimate(undefined);quantity('');setLive(false);agree(false);demoMode(false)
        setView(undefined);downloadable.current=undefined;return
      }
      const opts=op==='ask'?{provider:live?'deepseek':'mock',confirmed:live&&consent,text:draft.trim()}:(op==='quote'||op==='demo')?{count:Number(count)}:{}
      const r=await api({op,session,revision:turns.length,...opts})
      if(op==='ask'){
        const {session:id,...clean}=r
        setSession(id);setTurns(t=>[...t,{text:draft.trim(),r:clean}]);write('');demoMode(false)
        attach(undefined);estimate(undefined);quantity('');setView(undefined);downloadable.current=undefined
      }else if(op==='generate'){
        const bytes=Uint8Array.from(atob(r.archive),c=>c.charCodeAt(0))
        const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('')
        if(sha!==r.sha256||r.quality.sha256!==sha||r.status!=='GENERATED'||r.nativeDRC!=='NOT_RUN')throw Error('工程校验异常，停止下载。')
        downloadable.current=new Blob([bytes],{type:'application/octet-stream'})
        attach(r)
      }else estimate(r)
    }catch(e){warn(e instanceof Error&&e.message.length<90?e.message:'本地服务不可用，请检查进程。')}
    finally{setBusy('')}
  }
  async function edit(op:string,extra:object){
    if(busy||dirty)return
    setBusy(op);warn('')
    try{
      const r=await api({op,session,revision:turns.length,...extra})
      if(r.archive){
        const {archive,...rev}=r
        const bytes=Uint8Array.from(atob(archive),c=>c.charCodeAt(0))
        const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('')
        if(sha!==r.sha256||r.quality.sha256!==sha||r.nativeDRC!=='NOT_RUN')throw Error('工程回读失败，请重新读取版本。')
        downloadable.current=new Blob([bytes],{type:'application/octet-stream'})
        setView({...rev,archive})
        if(op!=='inspect'||rev.version!==(view?.version||0)){
          stage(undefined);assess(undefined);choose('standard')
          say(op==='inspect'?'重新读取':op==='apply'?'确认应用':op==='restore'?'恢复版本':'撤销上一步','当前 V'+rev.version+' · '+rev.file+'，原生 DRC 待验证。')
        }
        if(op!=='inspect'||(view===undefined&&rev.version>0)){
          estimate(undefined)
          if((data.id==='RC'||data.id==='LED')&&quote && /^[1-9][0-9]{0,3}$/.test(count)){
            try{await reprice(rev)}catch{warn('工程已更新，核价未完成。请检查价格表后重新核价。')}
          }
        }
      }
      return r
    }catch{
      // A lost response may follow a successful apply. Require a fresh server snapshot.
      stage(undefined);assess(undefined);downloadable.current=undefined;setView(undefined);estimate(undefined)
      warn('修改未确认。请重新查看工程，核实当前版本。')
    }finally{setBusy('')}
  }
  async function candidate(op:'lettering'|'layout'|'optimize'|'compose'|'organize'|'study',target?:'ADC'|'NODE'){
    if(!project||busy||dirty)return
    const current=view||project
    setBusy(op);warn('')
    try{
      const r=await api({op,session,revision:turns.length,version:view?.version||0,sha256:current.sha256,...(op==='study'?{target}:{})})
      const data=Uint8Array.from(atob(r.archive),c=>c.charCodeAt(0))
      const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),v=>v.toString(16).padStart(2,'0')).join('')
      if((op==='layout'&&!r.layout)||((op==='optimize'||op==='compose')&&(!r.optimization||r.quality.decision!=='GEOMETRY_OK'))||((op==='compose')!==!!r.combination)||sha!==r.sha256||r.quality.sha256!==sha||r.source!==current.sha256||r.status!=='CANDIDATE'||r.nativeDRC!=='NOT_RUN')throw Error()
      if(op==='organize'&&(!r.layout||r.zones?.pins!==project.counts.pins))throw Error()
      if(op==='study'&&(r.study?.target!==target||r.study?.sourceFamily!==last?.parameters?.id||r.study?.params?.layers!==last?.parameters?.layers||r.study?.filters?.length!==8||
        r.study?.sheet?.pins!==(target==='NODE'?142:73)||r.study?.materials?.length!==(target==='NODE'?42:25)||r.quality.decision!=='GEOMETRY_OK'))throw Error()
      record(items=>[...items.slice(-11),{op,...(op==='study'?{target,filters:r.study.filters,sheet:r.study.sheet,counts:r.study.counts}:{}),file:r.file,sha256:sha,source:r.source,score:r.quality.score,nativeDRC:r.nativeDRC}])
      return r
    }catch{warn('无法验证修正副本，已保留原件。')}
    finally{setBusy('')}
  }
  function report(){
    const result={version:'S25-S27',journal,assessment,tier:assessment?tier:undefined,copies,edit:view?{...view,archive:undefined}:undefined,app:'CostPilot-AI',release:false,mode:live?'deepseek':'mock',turns:turns.map(t=>t.r),
      quote,project:project?{...project,archive:undefined,geometry:undefined}:undefined,nativeDRC:'NOT_RUN'}
    save('CostPilot_S24_'+Date.now()+'.json',new Blob([JSON.stringify(result,null,2)],{type:'application/json'}))
  }
  return <div className="cp">
    <header className="cp-top"><div className="cp-wrap">
      <div className="cp-logo"><span><Icon path="M2 12h5l3-8 4 16 3-8h5" size={25}/></span>CostPilot <em>AI</em></div>
      <div className="cp-title">对话设计</div><div className="cp-flex"/>
      {integrated&&<a href="/">项目总览</a>}

      {bank&&<Guide81 onMcu={()=>setMode('mcu')}/>}
      {!bank&&<><button onClick={()=>help.current?.showModal()}><Icon path="M3 4h7l2 2 2-2h7v15h-7l-2 2-2-2H3zM12 6v15"/>能力清单</button>
      <button className="cp-outline" disabled={!!busy} onClick={()=>act('reset')}><Icon path="M12 5v14M5 12h14"/>新对话</button></>}
    </div></header>
    <main className="cp-wrap cp-main">
      <div className="cp-head"><h1>电路设计工作台</h1><span className="cp-chip">V1.6 · 网表评审</span><div className="cp-flex"/><span className="cp-small cp-mode"><i/>{bank?(catalog?.live?'可选 DeepSeek':'本地规则'):(catalog?(live?'DeepSeek · 联网':'Mock · 本地离线'):'等待连接')}</span></div>
      <div className="cp-tags">{[['intake','项目资料'],['plan','电路方案'],['custom','网表画板'],['route','参考板布线'],['mcu','MCU 最小系统'],['active','有源信号板'],['mixed','混合信号板'],['bank','多路 RC'],...(!catalog||catalog.bankOnly?[]:[['classic','经典工作台']])].map(([id,v])=>
        <button key={id} aria-pressed={mode===id} className={mode===id?'cp-primary':'cp-outline'} onClick={()=>setMode(id)}>{v}</button>)}</div>
      <div hidden={mode!=='intake'}><Intake save={save} onPlan={file=>{setBrief(file);setMode('plan');window.scrollTo(0,0)}} /></div>
      <div hidden={mode!=='plan'}><Planner save={save} incoming={brief} back={()=>setMode('intake')}/></div>
      <div hidden={mode!=='custom'}><CustomBoard save={save}/></div>
      <div hidden={mode!=='route'}><Active60 live={!!catalog?.live} route api={api} save={save}/></div>
      <div hidden={mode!=='mcu'}><Active60 live={!!catalog?.live} mcu api={api} save={save}/></div>
      <div hidden={mode!=='active'}><Active60 live={!!catalog?.live} api={api} save={save}/></div>
      <div hidden={mode!=='mixed'}><Mixed33 api={api} save={save} online={!!catalog?.live}/></div>
      <div hidden={mode!=='bank'}><Bank30 api={api} save={save} online={!!catalog?.live}/></div>
      <div hidden={bank}><div className="cp-grid">
        <section className="cp-card cp-chat">
          <div className="cp-bar"><b><Icon path="M4 4h16v13H9l-5 4zM8 9h8m-8 4h5"/>设计对话</b>
            <button onClick={report} disabled={!last||!!busy}><Icon path="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5" size={16}/>导出记录</button></div>
          <div ref={scroll} className="cp-history" aria-live="polite">
            {!last&&!busy?<div className="cp-start">
              <div className="cp-kicker"><span/> 从需求开始</div><h2>你想设计什么电路？</h2>
              <p>描述功能、电压和板框尺寸。缺少关键参数时，我会先追问。</p>
              <div className="cp-reopen"><b>继续编辑嘉立创工程</b>
                <p>支持四层或六层 CostPilot 八路 ADC、采集节点。只在本机核对，保留原文件。</p>
                <input type="file" aria-label="导入嘉立创原生工程" accept=".epro2" disabled={frozen||dirty||live}
                  onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void reopen(f)}}/>
                {(live||dirty)&&<small>切回离线并清空输入框即可导入。</small>}
              </div>
              <Inventory25 locked={frozen||dirty||live} save={save}/>
              <div className="cp-small">选择示例填入输入框</div>
              {samples.map(([name,note,msg,icon])=><button key={name} className="cp-preset" disabled={frozen} onClick={()=>{write(msg);input.current?.focus()}}>
                <span><Icon path={icon} size={21}/></span><strong>{name}</strong><small>{note}</small><div className="cp-flex"/><Icon path="M6 18 18 6M6 6h12v12" size={16}/>
              </button>)}
            </div>:turns.map(({text,r},i)=><div className="cp-turn" key={i}>
              <div className="cp-user">{text}</div>
              <section><b>CostPilot</b> <code>{r.status}</code>
              <p>{r.question||answers[r.status]||r.reason}</p>
              {r.reason&&<small>{r.reason}</small>}
              <div className="cp-small">{r.model} · {r.attempts?.length} 次{r.provider==='mock'?'本地解析':'调用'} · 第 {i+1} 轮 {r.status==='PROVIDER_ERROR'&&r.attempts?.slice(-1)[0]?.code}</div></section>
            </div>)}
            {project&&<EditThread events={journal} preview={proposal} disabled={!!busy||dirty} confirm={confirm}
              cancel={()=>{stage(undefined);say('取消','已保留当前版本。')}} target={data.id==='RC'?Number(data.hz):undefined}/>}
            {busy&&<div className="cp-wait">{busy==='ask'?(live?'正在请求 DeepSeek…':'正在核对参数…'):busy==='generate'?'正在生成并回读工程…':'正在处理…'}</div>}
          </div>
          <div className="cp-compose">
            {err&&<p className="cp-warn" role="alert">{err} {!catalog&&<button onClick={connect}>重试</button>}</p>}
            {live&&!session&&<label className="cp-warn"><input type="checkbox" checked={consent} onChange={e=>agree(e.target.checked)}/> 允许本次对话将用户原文发往 DeepSeek，每轮最多 3 次付费调用。</label>}
            {project&&<div className="cp-hint">当前工程 · V{view?.version||0} · {String(data.id)}　{data.id==='RC'?'例如「把 R1 改为 68 kΩ」':data.id==='NODE'||data.id==='ADC'?'例如「CH0 到 CH3 电容改为 15 nF」':data.id==='LED'?'例如「把 R1 改为 10 kΩ」':'仅支持工程查询及可用副本'}</div>}
            <div className="cp-input"><textarea ref={input} aria-label="设计需求" rows={3} maxLength={project?96:2000} disabled={frozen} value={draft} placeholder={project?'输入修改指令，例如把 R1 改为 68 kΩ':last?'补充参数，例如“负载 30 mA”':'例如，做一块 3.3 V 转 1.8 V 的 LDO 小板…'} onChange={e=>{stage(undefined);write(e.target.value)}}
              onKeyDown={e=>{if(!e.nativeEvent.isComposing&&e.key==='Enter'&&!e.shiftKey){e.preventDefault();if(askReady)act('ask')}}}/>
              <div className="cp-rail"><select disabled={frozen||!!session} aria-label="运行模式" value={live?'deepseek':'mock'} onChange={e=>{setLive(e.target.value==='deepseek');agree(false)}}>
                <option value="mock">Mock · 离线</option><option value="deepseek" disabled={!catalog?.live}>DeepSeek {catalog?.live?'· 联网':'· 未配置'}</option></select>
                <button className="cp-primary" disabled={!askReady} onClick={()=>act('ask')}>{project?'预览影响':'发送'} <Icon path="M12 20V4m-7 7 7-7 7 7"/></button></div>
            </div>
            <div className="cp-hint">{project?'工程修改仅在本地解析。请先预览再确认，换项目请点新对话。':'Enter 发送 · Shift + Enter 换行 · 请勿输入密钥'}</div>
          </div>
        </section>
        <aside className="cp-card cp-inspect">
          {project?.origin&&<div className="cp-reopen"><b>{project.origin.profile} · 原生工程编辑副本</b>
            <p>已核对 {project.origin.pins} 个焊盘网络。移除 {project.origin.cacheRemoved} 个铺铜缓存，导出后要重铺。</p>
            <small>原件 {project.origin.sha256.slice(0,12)} · V0 {project.sha256.slice(0,12)}</small>
          </div>}
          {project?.geometry.schematic&&<RcSheet data={view?.graph.schematic??project.geometry.schematic}/>}
          <Board key={view?.sha256||project?.sha256} geometry={view?.graph.geometry||project?.geometry} width={Number(data.width)} height={Number(data.height)}/>
          {project&&downloadable.current&&project.materialRows?.length>0&&<Acquisition
            main={{sha256:view?.sha256||project.sha256,file:view?.file||project.file,archive:view?.archive||project.archive,rows:view?.graph.materials?.rows||project.materialRows}}
            original={{sha256:project.sha256,file:project.file,archive:project.archive,rows:project.materialRows}}
            origin={project.origin} version={view?.version||0} fill={fill} diagram={view?.graph.diagram||project.diagram}
            key={project.sha256+'-'+(view?.version||0)} family={String(data.id)}
            rows={view?.graph?.materials?.rows||project.materialRows} sha={view?.sha256||project.sha256}
            make={target=>candidate('study',target)} locked={!!busy||dirty||!!proposal} save={save}/>}
          {project&&<Quality key={'quality-'+(view?.sha256||project.sha256)} grade={view?.quality||project.quality} disabled={!!busy||dirty} bus={data.id==='BUS'} combo={data.id==='BUS'} make={candidate} save={save}/>}
          <div className="cp-panel"><div className="cp-rail"><h3>{edited?'原始需求与依据':'参数与依据'}</h3><span className="cp-chip">{project?'已生成':valid?'已校验':last?.status==='NEEDS_INPUT'?'待补充':last?'已停止':'等待输入'}</span></div>
          {!Object.keys(data).length&&<div className="cp-empty">发送需求后，在这里核对参数、单位和原文出处。</div>}
          {Object.entries(data).map(([k,v])=><div key={k} className="cp-field"><span>{catalog?.units[k]||k}</span><b>{v}</b><small>{last?.evidence?.[k]?.map(e=>'第'+e.turn+'轮 · '+e.quote).join('，')}</small></div>)}
          {last?.missing?.map(k=><div key={k} className="cp-warn">请确认 {catalog?.units[k]||k}</div>)}
          {project?<div className="cp-got">
            <p>{project.counts.parts} 器件 · {project.counts.pins} 焊盘 · {project.counts.nets} 网络 · {project.counts.vias} 过孔</p>
            {view&&<Versions rev={view} disabled={!!busy||dirty} send={edit}/>}
            <Editor count={count} fill={fill} key={project.sha256} view={view} disabled={!!busy||dirty} request={edit}/>
            <button className="cp-primary cp-wide" disabled={!!busy||dirty||!downloadable.current} onClick={()=>downloadable.current&&save(view?.file||project.file,downloadable.current)}>{edited?'下载修改工程 .epro2':'下载评审工程 .epro2'}</button>
            <p className="cp-warn">原生 DRC 未运行。导入后请重铺、全检，再保存并关闭双标签，重开复检。</p>
          </div>:<button disabled={!ready} className="cp-primary cp-wide" onClick={()=>act('generate')}>确认参数并生成工程 <Icon path="M4 12h16m-6-6 6 6-6 6"/></button>}
          {data.id!=='ADC'&&data.id!=='NODE'&&<>
          <h3 className="cp-price">物料估算</h3>
          {edited&&!quote&&<p className="cp-warn">旧报价已失效。请按当前版本重新核价。</p>}
          <div className="cp-count"><input aria-label="套数" inputMode="numeric" value={count} disabled={!ready} onChange={e=>{quantity(e.target.value);estimate(undefined);assess(undefined)}} placeholder="输入套数"/>套
            <button className="cp-outline" disabled={!ready||!(/^[1-9][0-9]{0,3}$/.test(count))} onClick={()=>act(demo?'demo':'quote')}>{view?.version?'重新核价':'查看三档'}</button></div>
          {valid&&<label className="cp-check"><input type="checkbox" checked={demo} disabled={!ready} onChange={e=>{demoMode(e.target.checked);estimate(undefined);assess(undefined)}}/>使用模拟单价演示（非真实报价）</label>}
          {project&&(data.id==='RC'||data.id==='LED')&&<button className="cp-outline cp-wide d15-button"
            disabled={!ready||!downloadable.current||!(/^[1-9][0-9]{0,3}$/.test(count))} onClick={inspectCost}>比较保护方案与替代料</button>}
          {assessment&&<CostDecision result={assessment} tier={tier} select={choose} fill={fill} disabled={!!busy||dirty}/>}
          {quote?<Estimate q={quote}/>:<div className="cp-small">板框或装配不同，仅展示方案差异。</div>}</>}
          </div>
        </aside>
      </div>
      </div><footer>CostPilot AI · 本地预览版 <span>软件评审用途 · 未验证实物性能</span></footer>
    </main>
    <dialog ref={help} className="cp-dialog"><div className="cp-rail"><h3>能力清单</h3><button onClick={()=>help.current?.close()}>关闭 ×</button></div>
      <p>选择电路族，查看已支持的参考规格。所有关键参数仍需由你明确提供。</p>
      <div className="cp-tags">{catalog?.circuits.map(x=><button className={selection===x.id?'cp-primary':'cp-outline'} key={x.id} onClick={()=>pick(x.id)}>{x.id}</button>)}</div>
      {spec&&<><h3>{spec.label}</h3><p>{spec.limits} · {spec.quote?'可估算三档物料':'未覆盖三档估算'}</p>
      {spec.profiles.map((f,i)=><p key={i}>{Object.entries(f).filter(([k])=>k!=='id').map(([k,v])=>catalog?.units[k]+' '+v).join(' / ')}</p>)}</>}
      <PartsLibrary/><hr/><p>本地会话最多 12 轮，30 分钟无新消息后失效。刷新后请新建对话。导出记录含参数原文片段，请先复核再分享。</p>
      <p>离线模式使用规则解析。联网模式仅在本机启用并明确同意后使用 deepseek-flash。请勿在页面输入凭据。</p>
    </dialog>
  </div>
}
