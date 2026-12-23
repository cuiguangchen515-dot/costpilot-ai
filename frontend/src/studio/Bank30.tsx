import {useState} from 'react'
import {Board,type Geometry} from './Board'
import {Sheet,type Drawing} from './Sheet18'
import './bank30.css'

type Spec=number[][]
type Preview={spec:Spec,hz:number[],parts:number,ticket:string,provider:string}
type Project={spec:Spec,hz:number[],diagram:Drawing,geometry:Geometry,height:number,sha256:string,
 file:string,archive:string,counts:Record<string,number>,rows:{ref:string,value:string,model:string,supplier:string}[]}
type Book={total:number,boards:number,lines:Record<string,{model:string,unit:number,refs:string[],qty:number,subtotal:number}>}
type Summary={current:Book,previous:Book|null,delta:number|null}
type Props={api:(obj:object,path?:string)=>Promise<any>,save:(file:string,data:Blob)=>void,online:boolean}
const duo='设计 2 路 RC 低通，每级 10kΩ，CH1 一级 10nF，CH2 一级 15nF'
const quad='做 4 路 RC 低通，每级 10kΩ，CH1 一级 10nF，CH2 两级 15nF，CH3 一级 15nF，CH4 两级 10nF'
const edit='把 CH2 改成两级 10nF'
const show=([n,c]:number[])=>n+' 级 × '+c+' nF'
const money=(n:number)=>(n/10000).toFixed(4)
const hints:Record<string,string>={NEED_SPEC:'请按示例写明路数、电阻和各路级数、电容。',CHANNEL_CONFLICT:'通道重复或超出范围。',UNSUPPORTED_TEXT:'请按示例指定 CH、级数或电容值。暂不支持其他改动。',MODEL_RESPONSE:'模型调用失败或返回格式异常。',MODEL_MISMATCH:'模型结果与输入不符，本次已拦截。',NO_CHANGE:'修改前后相同。',STALE:'预览已失效，请重新预览。',UNSUPPORTED_IMPORT:'仅支持本模块原样导出的工程。'}

export function Bank30({api,save,online}:Props){
 const [text,set]=useState(duo), [live,allow]=useState(false), [error,warn]=useState(''),[busy,wait]=useState(false)
 const [history,record]=useState<Project[]>([]),[idx,go]=useState(-1),[plan,pending]=useState<Preview>()
 const [cost,quote]=useState<Summary>(),[count,lot]=useState('100')
 const p=history[idx],prev=history[idx-1]
 function invalidate(value:string){set(value);pending(undefined);allow(false);warn('')}
 function select(i:number){go(i);quote(undefined);invalidate(i<0?duo:'')}
 function push(x:Project,reset=false){
   const next=reset?[x]:[...history.slice(0,idx+1),x].slice(-30)
   record(next);select(next.length-1)
 }
 async function run(task:()=>Promise<void>){
   warn('');wait(true)
   try{await task()}catch(e){const k=(e as Error).message;warn(hints[k]||k)}finally{wait(false);allow(false)}
 }
 const request=(body:object)=>api({op:'bank30',...body})
 return <div className="bank30">
 <fieldset disabled={busy}>
  <section className="b30-panel"><div className="b30-bar"><b>{p?'修改通道 · V'+(idx+1):'多路 RC 低通设计'}</b>
   {p&&<><button disabled={!prev} onClick={()=>select(idx-1)}>撤销</button>
   <button disabled={!history[idx+1]} onClick={()=>select(idx+1)}>重做</button>
   <button onClick={()=>{if(confirm('清空当前工作台版本记录？')){record([]);select(-1)}}}>重新设计</button></>}
   <label className="b30-file">重开原始导出件<input type="file" accept=".epro2" onChange={e=>{
    const f=e.target.files?.[0];e.target.value=''
    if(f&&(!p||confirm('成功导入后会替换当前工作台历史，是否继续？')))run(async()=>{
     if(f.size>800000)throw Error('文件过大')
     let s='';for(const b of new Uint8Array(await f.arrayBuffer()))s+=String.fromCharCode(b)
     push((await api({op:'bank30_import',archive:btoa(s)},'/api/studio/reopen')).project,true)
    })
   }}/></label></div>
   <p>2–4 路共地 · 各路一或两级 · 每级 10 kΩ，同路等容 10 或 15 nF · 无缓冲，空载理论值</p>
   <div className="b30-bar">{(p?[edit,'把 CH3 电容改为 10nF','CH2 改为一级 15nF']: [duo,quad]).map((v,i)=>
    (!p||i!==1||p.spec.length>=3)&&<button key={v} onClick={()=>invalidate(v)}>{p?v:i?'四路混合示例':'双路示例'}</button>)}</div>
   <textarea aria-label="电路需求" rows={2} value={text} maxLength={320} placeholder={edit} onChange={e=>invalidate(e.target.value)}/>
   <div className="b30-bar"><button className="cp-primary" disabled={!text.trim()} onClick={()=>run(async()=>{
     pending(undefined);pending(await request({text,provider:live?'deepseek':'local',consent:live,before:p?.spec??null}))
    })}>{busy?'处理中…':'预览变更'}</button>
    {online?<label><input type="checkbox" checked={live} onChange={e=>{allow(e.target.checked);pending(undefined)}}/> 本次将文字和通道参数发给 DeepSeek，可能计费</label>:<small>本地规则 · 联网调用关闭</small>}</div>
   {error&&<p role="alert">{error}</p>}
   {plan&&<div className="b30-plan"><b>{plan.provider==='deepseek'?'DeepSeek':'本地解析'} · {p?p.rows.length+' → ':''}{plan.parts} 个器件</b>
    {plan.spec.map((v,i)=><p key={i}>CH{i+1}　{p?show(p.spec[i])+' → ':''}{show(v)}　{plan.hz[i]} Hz</p>)}
    <button className="cp-primary" onClick={()=>run(async()=>push((await request({ticket:plan.ticket})).project))}>确认并生成原理图与 PCB</button></div>}
  </section>
  {p&&<>
  <section className="b30-panel">
   <div className="b30-bar"><b>{p.file}</b><button className="cp-primary" onClick={()=>save(p.file,new Blob([Uint8Array.from(atob(p.archive),v=>v.charCodeAt(0))]))}>导出 .epro2</button>
    <small>34 × {p.height} mm · {p.counts.parts} 件 · {p.counts.nets} 网 · {p.counts.tracks} 段走线 · 原生 DRC 待验</small></div>
   <div className="b30-view"><Sheet d={p.diagram}/><Board key={p.sha256} geometry={p.geometry} width={34} height={p.height}/></div>
   {p.spec.map((v,i)=><p key={i}>CH{i+1}　{show(v)}　{prev?prev.hz[i]+' → ':''}{p.hz[i]} Hz</p>)}
   <details><summary>物料清单与工程校验值</summary><code>{p.sha256}</code>
   {p.rows.map(r=><p key={r.ref}>{r.ref}　{r.value}　{r.model}　{r.supplier}</p>)}</details>
  </section>
  <section className="b30-panel"><b>同批量物料试算</b>
   <p>仅用固定虚构单价，接插件未绑定。未含板费、贴装与运费。真实报价 INCOMPLETE，禁止据此采购。</p>
   <div className="b30-bar"><label>板数 <input type="number" min="1" max="10000" value={count} onChange={e=>{lot(e.target.value);quote(undefined)}}/></label>
   <button className="cp-primary" disabled={!/^[1-9]\d{0,3}$|^10000$/.test(count)}
    onClick={()=>run(async()=>quote(await request({count:Number(count),spec:p.spec,before:prev?.spec??null})))}>重新核价</button></div>
   {cost&&<><h3>演示合计　{cost.previous?'¥'+money(cost.previous.total)+' → ':''}¥{money(cost.current.total)}
    {cost.delta!==null?'　差额 '+(cost.delta>0?'+':'')+money(cost.delta)+' 元':''}</h3>
    <table><thead><tr><th>物料</th><th>单价 / 元</th><th>上版数量</th><th>现版数量</th><th>现版小计</th></tr></thead>
    <tbody>{[...new Set([...Object.keys(cost.previous?.lines||{}),...Object.keys(cost.current.lines)])].map(k=>{
      const a=cost.previous?.lines[k],b=cost.current.lines[k]
      return <tr key={k}><td>{k}</td><td>{money((b||a!).unit)}</td><td>{cost.previous?a?.qty||0:'—'}</td><td>{b?.qty||0}</td><td>{money(b?.subtotal||0)}</td></tr>
    })}</tbody></table>
    <button onClick={()=>save('RC30_DEMO.json',new Blob([JSON.stringify({release:false,before:prev?.sha256,current:p.sha256,cost},null,2)]))}>导出试算记录</button></>}
  </section></>}
 </fieldset></div>
}
