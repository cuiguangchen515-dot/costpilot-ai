import {useEffect,useRef,useState} from 'react'
import './planner.css'
import {Stock} from './Stock'
import {Delivery} from './Delivery'
import {CircuitPCB} from './CircuitPCB'
import {Schematic} from './Schematic'

type Edit=string|{sku:string,fen:number}
type Part={model:string,sku:string,units:number,ref:string,group:string,brand:string,note:string,url?:string,basis:string,unitFen:number|null,subtotal:number|null}
type Variant={title:string,estimate:number,batch:number,missing:number,margin:number|null,state:string,groups:Record<string,string>,lines:Part[],issues:{level:string,text:string}[],logicMa:number,regulatorA:number|null,originCount:number,
 pins:{pin:string,signal:string,source:string}[],wires:{a:string,net:string,b:string}[],flags:string[]}
type Plan={design:{name:string,requirements:Record<string,string>,sourceDigest:string},digest:string,history:Edit[],alternatives:Variant[],selected:string,state:{tier:number,qty:number,origin:string,vin:number[],budget:[number,boolean]|null},disclaimer:string}
type Props={incoming?:object,save:(n:string,b:Blob)=>void,back:()=>void}
const money=(v:number|null)=>v===null?'待询价':'¥'+(v/100).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})
const describe=(v:Edit)=>typeof v==='string'?v:v.sku+' 单价 '+money(v.fen)
const tabs=['方案架构','物料与成本','引脚与连接','检查结果','修改记录','嘉立创原理图','PCB 布局布线','工程检查与交付','现货核价']
function Matrix({v}:{v:Variant}){
  const branches=Object.keys(v.groups).filter(k=>k!=='主控'&&k!=='输入电源')
  return <section className="pl-matrix">
    <div className="pl-hub"><small>逻辑电源</small><b>{v.groups['输入电源']}</b>
      <span>3.3 V 域 · 已建模负载假设 {v.logicMa} mA</span></div>
    <div className="pl-hub pl-cpu"><small>控制核心</small><b>{v.groups['主控']}</b>
      <span>{v.pins.length} 个信号已分配候选引脚</span></div>
    <div className="pl-edges">{branches.map(k=><article key={k}><b>{k}</b><p>{v.groups[k]}</p>
      <small>{v.lines.filter(x=>x.group===k).map(x=>x.model).join(' · ')||'待明确'}</small></article>)}</div>
  </section>
}
function Price({row,edit}:{row:Part,edit:(e:Edit)=>void}){
  const [text,set]=useState(row.unitFen===null?'':(row.unitFen/100).toFixed(2))
  const valid=/^(0|[1-9]\d{0,5})(\.\d{1,2})?$/.test(text)
  const n=Math.round(Number(text)*100)
  return <div className="pl-price"><input aria-label={row.model+' 单价'} maxLength={9} value={text} inputMode="decimal" placeholder="元" onChange={e=>set(e.target.value)}/>
    <button disabled={!valid||n===row.unitFen&&row.basis==='用户录入'} onClick={()=>edit({sku:row.sku,fen:n})}>应用</button></div>
}
export function Planner({save,incoming,back}:Props){
  const [plan,P]=useState<Plan>(),[text,X]=useState(''),[tab,T]=useState(0),[busy,B]=useState(false)
  const [notice,M]=useState(''),[error,E]=useState(''),[dirty,D]=useState(false)
  const baseline=useRef('')
  const ref=useRef<HTMLInputElement>(null),seq=useRef(0)
  const current=plan?.alternatives[plan.state.tier]
  async function run(body:object,replace=false,opened=''){
    const id=++seq.current
    B(true);E('');M('')
    try{
      const data=JSON.stringify({op:'plan',...body})
      if(new Blob([data]).size>24000000)throw Error('设计数据过大，请分项目整理。')
      const response=await fetch('/api/intake',{method:'POST',headers:{'Content-Type':'application/json','X-CostPilot':'s9'},body:data})
      if(!response.ok)throw Error('本地服务不可用。请检查启动窗口。')
      const out=await response.json()
      if(id!==seq.current)return
      if(out.status!=='OK'||out.release!==false||out.plan?.release!==false)throw Error(out.reason||'未生成方案。')
      const next:Plan=out.plan
      const chosen=next.alternatives[next.state.tier]
      if(replace){
        T(0)
        const summary=next.design.name+' · '+next.selected+' · '+next.history.length+' 次修改'
        M(opened?'已重开并复算 '+opened+'　'+summary:'已按确认的需求重新计算。请先检查待解决项。')
      }
      else if(current){
        const delta=chosen.estimate-current.estimate
        const old=plan!.state.qty
        const change=old===next.state.qty?'':'数量 '+old+' → '+next.state.qty+' 套。'
        M(change+(chosen.missing||current.missing?'缺少单价，不比较差价。':'单板估算变化 '+(delta>0?'+':'')+money(delta)+'，整批变化 '+money(chosen.batch-current.batch)+'。')+' 原需求文件保持不变。')
      }
      if(replace)baseline.current=opened?next.digest:''
      P(next);X('');D(baseline.current!==next.digest)
    }catch(e){if(id===seq.current)E((e as Error).message+(plan?' 仍显示上一次成功的方案。':''))}
    finally{if(id===seq.current)B(false)}
  }
  function canReplace(){
    return (!dirty&&!text.trim())||window.confirm('替换当前方案会丢失未保存的修改和输入，继续吗？')
  }
  useEffect(()=>{if(incoming){if(canReplace())void run({design:incoming},true);else E('已保留原方案，未加载新需求。')}},[incoming])
  useEffect(()=>{if(!dirty)return
    const fn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=''}
    window.addEventListener('beforeunload',fn);return()=>window.removeEventListener('beforeunload',fn)},[dirty])
  async function open(f:File){
    if(!canReplace()){
      M('');E('已取消打开 '+f.name+'，仍保留 '+(plan?.design.name||'当前方案')+' · '+(plan?.selected||'')+'。')
      return
    }
    E('');M('');B(true)
    try{
      if(f.size>24000000)throw Error()
      const a=JSON.parse(await f.text())
      await run(a?.schema==='costpilot.circuit-plan/1'?{saved:a}:{design:a},true,f.name||'方案文件')
    }catch{B(false);E('请选择原始 .design.json 或 .plan.json。原方案已保留。')}
  }
  function edit(v:Edit){if(plan&&!busy)void run({design:plan.design,history:plan.history,edit:v})}
  function undo(all=false){if(plan&&!busy)void run({design:plan.design,history:all?[]:plan.history.slice(0,-1)})}
  const name='CP_'+(plan?.design.name||'').replace(/[^\w\u4e00-\u9fff-]+/g,'_')
  function download(csv=false){
    if(!plan||!current)return
    E('');M('')
    const snapshot=name+'_'+plan.selected+'_'+plan.digest.slice(0,12).toUpperCase()+'.plan.json'
    if(csv){
      const rows=[['用途','候选物料','原位号','品牌线索','每板用量','整批用量','单价 CNY','每板小计 CNY','依据','备注','状态'],
        ...current.lines.map(x=>[x.group,x.model,x.ref,x.brand,x.units||'待定',x.units?x.units*plan.state.qty:'待定',x.unitFen===null?'':(x.unitFen/100).toFixed(2),x.subtotal===null||!x.units?'':(x.subtotal/100).toFixed(2),x.basis,x.note,'规划估算 · 禁止直接下单'])]
      const data=rows.map(r=>r.map(x=>'"'+String(x).replace(/^[\s\u0000-\u001f]*[=+@-]/,m=>"'"+m).replace(/"/g,'""')+'"').join(',')).join('\r\n')
      save(name+'_'+current.title+'_BOM.csv',new Blob(['\ufeff'+data],{type:'text/csv;charset=utf-8'}))
    }else{
      save(snapshot,new Blob([JSON.stringify(plan)],{type:'application/json'}))
      baseline.current=plan.digest;D(false)
    }
    const file=csv?name+'_'+current.title+'_BOM.csv':snapshot
    M('已请求下载 '+file+'。'+(text.trim()?'未应用的输入不包含在文件中。':'')+(csv?'':'文件含完整需求和修改记录，请本机保管。'))
  }
  const st=plan?.state,r=plan?.design.requirements
  const blockers=current?.issues.filter(x=>x.level==='BLOCK')||[]
  return <section className="pl">
    <div className="pl-top"><div><h2>{plan?.design.name||'电路方案设计'}</h2>
    <p>{plan?'独立方案快照 · 需求指纹 '+plan.design.sourceDigest.slice(0,10)+' · 修改 '+plan.history.length+' 次 · '+plan.selected+' · '+plan.digest.slice(0,8):'从确认过的项目需求开始，比较架构、物料与连接。'}</p></div>
    <div className="pl-actions"><input type="file" accept=".plan.json,.design.json,.json" hidden aria-label="导入设计或方案" ref={ref} onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void open(f)}}/>
      <button className="cp-outline" disabled={busy} onClick={()=>ref.current?.click()}>打开设计 / 方案</button>
      {plan&&<button className="cp-primary" disabled={busy} onClick={()=>download()}>保存方案{dirty?' ·':''}</button>}</div></div>
    {(busy||error||notice)&&<div role="status" className={'pl-msg'+(error?' pl-error':'')}>{busy?'正在复算…':error||notice}</div>}
    {!plan&&<div className="pl-blank"><div className="pl-icon">⇄</div><h3>先确认资料，再生成方案</h3><p>在「项目资料」确认并点击「生成三档电路方案」，或打开已有的 .design.json / .plan.json。<br/>可在测试包的 demos 目录找到两份脱敏设计输入。</p><button className="cp-primary" onClick={back}>进入项目资料 →</button></div>}
    {plan&&st&&current&&r&&<fieldset className="pl-body" disabled={busy}>
      <div className="pl-spec">{r.purpose}　·　{st.vin[0]===st.vin[1]?st.vin[0]:st.vin.join('–')} V　·　{r.current||'电流待补'}　·　{r.board}　·　{r.layers||'层数待定'}　·　{st.qty} 套　·　{st.origin}　·　{st.budget?money(st.budget[0])+(st.budget[1]?'/批':'/块'):'无可比预算'}</div>
      <div className="pl-options">{plan.alternatives.map((v,i)=>
        <button key={v.title} aria-pressed={i===st.tier} onClick={()=>{if(i!==st.tier)edit(v.title)}}>
          <span><b>{v.title}</b><small>{i===st.tier?'✓ 当前':'选择'}</small></span>
          <strong>{money(v.estimate)} <small>{v.missing?'已计价部分':'/ 块'}</small></strong>
          <p>{['基础配置，保留需求模块','增加反接及过流保护预留','增加监测与接口防护预留'][i]}</p>
          <span><small>整批 {money(v.batch)}</small><small>{v.missing?v.missing+' 项未计':v.margin===null?'暂无可比预算':(v.margin<0?'超出 ':'余量 ')+money(Math.abs(v.margin))+(st.budget?.[1]?'/批':'/块')}</small></span>
        </button>)}</div>
      <p className="pl-meta">单价默认使用演算假设，可逐项更改。此处未计 PCB、贴装、税运和采购阶梯。已展开的板上物料请另看「现货核价」。各档均需工程复核。</p>
      <div className={'pl-check'+(blockers.length?' pl-block':'')}><div><b>{blockers.length?blockers.length+' 项阻断 · 仅可保存草案':'候选方案 · 待工程复核'}</b>
        <p>{blockers[0]?.text||'未完成封装、负载、原理图、布线和 DRC 验证，不可直接投板。'}</p></div><button onClick={()=>T(3)}>查看检查结果 →</button></div>
      <div className="pl-panel">
        <nav>{tabs.map((label,i)=><button key={label} aria-pressed={tab===i} onClick={()=>T(i)}>{label}{i===3?' ('+current.issues.length+')':''}</button>)}</nav>
        {tab===8&&<Stock key={plan.digest} input={{op:'stock',saved:plan}} save={save}/>}
        {tab===7&&<Delivery key={plan.digest} plan={plan} save={save} blocked={!!blockers.length}/>}
        {tab===6&&<CircuitPCB key={plan.digest} plan={plan} save={save} blocked={!!blockers.length}/>}
        {tab===5&&<Schematic key={plan.digest} plan={plan} save={save} blocked={!!blockers.length}/> }
        {tab===0&&<><Matrix v={current}/><p className="pl-meta">模块分组示意，信号关系见「引脚与连接」。结构要求　{r.placement||'未指定'}</p></>}
        {tab===1&&<><div className="pl-top"><p>大陆品牌线索 {current.originCount} / {current.lines.length} 行，按候选行计数，非制造地认定。修改单价会同步各档同一物料。</p><button className="cp-outline" onClick={()=>download(true)}>下载 BOM</button></div>
         <div className="pl-scroll"><table><thead><tr>{['功能 / 位号','候选型号 · 品牌','每板','单价（元）','单板小计'].map(h=><th key={h}>{h}</th>)}</tr></thead>
          <tbody>{current.lines.map((x,i)=><tr key={i}><td>{x.group}<small>{x.ref}</small></td><td><b>{x.url?<a href={x.url} target="_blank" rel="noreferrer">{x.model} ↗</a>:x.model}</b><small>{x.brand}　{x.note}</small></td>
          <td>{x.units||'待定'}</td><td><Price row={x} key={plan.digest+x.sku} edit={edit}/><small>{x.basis}</small></td><td>{x.units?money(x.subtotal):'待定'}</td></tr>)}</tbody></table></div></>}
        {tab===2&&<div className="pl-scroll"><p className="pl-meta">仅表示信号关联。箭头不代表电流方向，原需求引脚优先，候选引脚仍需核查复用表和封装。</p>
          <table><thead><tr><th>信号</th><th>引脚</th><th>来源</th></tr></thead><tbody>
          {current.pins.map(x=><tr key={x.signal}><td>{x.signal}</td><td>{x.pin}</td><td>{x.source}</td></tr>)}</tbody></table>
          <table><thead><tr><th>端点 A</th><th>网络 / 关系</th><th>端点 B</th></tr></thead><tbody>
          {current.wires.map((v,i)=><tr key={i}><td>{v.a}</td><td>{v.net}</td><td>{v.b}</td></tr>)}</tbody></table></div>}
        {tab===3&&<><p className="pl-meta">已建模逻辑负载假设 {current.logicMa} mA，未计外部动力及未知器件。{current.regulatorA?'调压候选 '+current.regulatorA+' A 级。':''}</p>
          {[...blockers,...current.issues.filter(x=>x.level!=='BLOCK')].map((x,i)=><p key={i} className={'pl-item '+(x.level==='BLOCK'?'pl-stop':'')}><b>{x.level==='BLOCK'?'阻断':'复核'}</b>{x.text}</p>)}</>}
        {tab===4&&<><p className="pl-meta">原始要求保留在设计输入中。以下改动按顺序复算，正式变更请更新需求。</p>
          {plan.history.map((v,i)=><p className="pl-item" key={i}><b>{i+1}</b>{describe(v)}</p>)}
          {!plan.history.length&&<p>当前为初始方案。</p>}
          {!!plan.history.length&&<button className="cp-outline" onClick={()=>{if(window.confirm('清空本方案的全部修改并重算？'))undo(true)}}>恢复初始方案</button>}</>}
      </div>
      <div className="pl-edit"><b>修改方案</b><p>本地指令支持数量、预算、电压、引脚、模块和选型偏好。多条用逗号隔开。</p>
        <div className="pl-actions">{['数量改为 200 套','增加蜂鸣器','单板预算改为 40 元','国产优先','切换到低成本方案'].map(x=><button className="pl-preset" key={x} onClick={()=>X(x)}>{x}</button>)}</div>
        <div className="pl-actions"><input placeholder="例如 去掉 OLED，增加 LED，SDA 改到 GPIO8" aria-label="方案修改" maxLength={500} value={text} onChange={e=>X(e.target.value)}
          onKeyDown={e=>{if(e.key==='Enter'&&!e.nativeEvent.isComposing&&text.trim())edit(text)}}/>
          <button disabled={!plan.history.length} onClick={()=>undo()}>撤销</button>
          <button className="cp-primary" disabled={!text.trim()} onClick={()=>edit(text)}>修改并复算</button></div>
        {(error||notice)&&<p className={error?'pl-stop':''}>{error||notice}</p>}</div>
    </fieldset>}
  </section>
}
