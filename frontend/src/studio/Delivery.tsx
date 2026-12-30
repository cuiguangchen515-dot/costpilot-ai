import {useState} from 'react'
import './delivery.css'

type Plan={digest:string,selected:string}
type Issue={level:string,where:string,what:string,fix:string}
type Diff={before:string,added:string[],removed:string[],changed:string[],wires:string[],deltaFen:number|null,previousQty:number,qty:number}
type Report={release:false,approvedForFabrication:false,digest:string,project:string,qty:number,
  local:Record<string,number>,gerber:Record<string,number>,risks:Issue[],comparison:Diff|null,
  evidence:{status:string},native:{status:string}}
type Output={archive:string,report:Report,filename:string,sha256:string}
type Props={plan:Plan,blocked:boolean,save:(file:string,data:Blob)=>void}
const inputs=[
  ['native','嘉立创另存工程','.epro2',1500000],
  ['enet','配套原生网表','.enet',1000000],
  ['previous','上一版方案','.plan.json',1500000],
  ['evidence','复验截图与记录','.zip',10000000]
] as const
async function encode(file:File){
  const a=new Uint8Array(await file.arrayBuffer())
  let s=''
  for(let i=0;i<a.length;i+=8192)s+=String.fromCharCode(...a.subarray(i,i+8192))
  return btoa(s)
}
export function Delivery({plan,blocked,save}:Props){
  const [files,F]=useState<Record<string,File>>({})
  const [busy,B]=useState(false),[error,E]=useState(''),[notice,N]=useState('')
  const [result,R]=useState<Output|undefined>(undefined)
  const [epoch,T]=useState(0)
  const r=result?.report,c=r?.comparison
  function choose(k:string,f?:File){
    const next={...files};delete next[k]
    if(f)next[k]=f
    F(next);R(undefined);N('');E('');T(epoch+1)
  }
  async function run(check?:File){
    if(busy||blocked)return
    B(true);E('');N('');if(!check)R(undefined)
    try{
      if(!!files.native!==!!files.enet)throw Error('另存工程和原生网表需要成对选择。')
      if(files.evidence&&!files.native)throw Error('登记截图时请提供同一板的另存工程和网表。')
      const body:Record<string,unknown>={op:'delivery',saved:plan}
      for(const [k,label,suffix,max] of inputs){
        const f=files[k]
        if(!f)continue
        if(!f.size||f.size>max||!f.name.toLowerCase().endsWith(suffix))throw Error(label+' 格式或大小不符，限 '+max/1000000+' MB。')
        body[k]=k==='previous'?JSON.parse(await f.text()):await encode(f)
      }
      if(check){
        if(!check.size||check.size>3000000)throw Error('请选择当前工作台导出的评审 ZIP，限 3 MB。')
        body.verify=await encode(check)
      }
      const response=await fetch('/api/intake',{method:'POST',headers:{'Content-Type':'application/json','X-CostPilot':'s9'},body:JSON.stringify(body)})
      if(!response.ok)throw Error('请求过大或本地服务不可用，请核对附件。')
      const out=await response.json()
      if(out.status!=='OK'||out.release!==false)throw Error(out.reason||'检查未完成。')
      if(check){
        if(!result||out.checked?.digest!==plan.digest||out.checked.sha256!==result.sha256)throw Error('校验结果与当前评审包不一致。')
        N('回读一致 · '+out.checked.files+' 个文件 · '+result.sha256.slice(0,12))
      }else{
        if(!out.archive||out.report?.digest!==plan.digest||out.report.release!==false||out.report.approvedForFabrication!==false)throw Error('方案或交付状态异常。')
        R(out)
      }
    }catch(e){
      const message=(e as Error).message
      E(check?'复核未通过 · '+(check.name||'所选 ZIP')+' · '+message:message)
    }finally{B(false)}
  }
  function download(){
    if(!result||result.report.digest!==plan.digest||busy)return
    save(result.filename,new Blob([Uint8Array.from(atob(result.archive),ch=>ch.charCodeAt(0))],{type:'application/zip'}))
    N('已请求下载 '+result.filename)
  }
  return <section className="dl" aria-busy={busy}>
    <div className="pl-top"><div><h3>工程检查与交付</h3>
      <p>{plan.selected} · {plan.digest.slice(0,12).toUpperCase()} · 仅供评审</p></div>
      <button className="cp-primary" disabled={busy||blocked} onClick={()=>run()}>检查并生成评审包</button></div>
    <p>{blocked?'请先处理检查结果中的阻断项。':'根据已应用的方案重新生成原理图和 PCB。可先直接检查，也可同时核对嘉立创导出的另存工程和网表。'}</p>
    <div className="dl-files">{inputs.map(([k,label,suffix,max])=><div key={k}>
      <label>{label}<input key={epoch} aria-label={label} type="file" accept={suffix} disabled={busy}
        onChange={e=>{const f=e.target.files?.[0];if(f)choose(k,f)}}/></label>
      <span title={files[k]?.name}>{files[k]?.name||suffix+' · '+max/1000000+' MB'}</span>
      {files[k]&&<button type="button" aria-label={'移除'+label} disabled={busy} onClick={()=>choose(k)}>×</button>}</div>)}</div>
    <details><summary>如何补齐独立验板证据</summary>
      <p>先下载评审包，取出 Evidence/record.json。按同目录说明记录原理图检查、首轮 DRC、关标签、重开、第二轮 DRC 与飞线面板。记录和六张 PNG 压在 ZIP 根目录，随另存工程及网表一起选择。这里只登记材料，需人工核实画面。</p></details>
    {error&&<div className="dl-failure" role="alert"><strong>{error}</strong>
      {result&&<p>请重新选择本次生成的原始 ZIP。下方仅可下载本机生成的原包，所选文件未通过复核。</p>}</div>}
    {(busy||notice)&&<p role="status" className="sc-notice">{busy?'正在本机复算方案、核对网络并回读图层…':notice}</p>}
    {r&&result&&<div className="dl-result">
      {!error&&!busy&&<>
      <h4>本地检查通过 · 制造审批未完成</h4>
      <div className="dl-metrics">{[['器件',r.local.components],['焊盘',r.local.pads],['已解释未接脚',r.local.unassigned],['板上未连',r.local.unconnected],['最小铜间距',r.local.minGap+' mm']].map(([k,v])=><div key={k}><small>{k}</small><strong>{v}</strong></div>)}</div>
      <p>工程与网表　{r.native.status==='MATCH'?'与当前方案一致':'未提供'}　 · 　独立 ERC / DRC　{r.evidence.status==='PENDING_HUMAN'?'材料已登记，待人工审核':'待补证'}</p>
      {c&&<div className="dl-diff"><b>与 {c.before.slice(0,12)} 比较 · {c.previousQty} → {c.qty} 套</b>
        <p>新增 {c.added.join('、')||'无'}　移除 {c.removed.join('、')||'无'}　改值或改封装 {c.changed.join('、')||'无'}</p>
        <p>单板估算变化 {c.deltaFen===null?'缺少报价':(c.deltaFen>0?'+':'')+(c.deltaFen/100).toFixed(2)+' 元'} · 不计作实际降本</p>
        <details><summary>引脚网络变化 {c.wires.length} 处</summary>{c.wires.map(x=><p key={x}>{x}</p>)}</details></div>}
      <h4>需要复核的位置 · {r.risks.length}</h4>
      <div className="pl-scroll"><table><thead><tr><th>状态</th><th>位置</th><th>发现</th><th>处理建议</th></tr></thead>
        <tbody>{r.risks.map((x,i)=><tr key={i}><td>{x.level}</td><td>{x.where}</td><td>{x.what}</td><td>{x.fix}</td></tr>)}</tbody></table></div>
      <p>含可编辑工程、方案快照、BOM、坐标、引脚表、估算、风险报告和 {Object.keys(r.gerber).length} 个评审用 Gerber 图层。含原始需求资料，分享前请脱敏。报价不完整，禁止直接投板。</p>
      </>}
      <div className="sc-actions"><button className="cp-primary" disabled={busy} onClick={download}>{error?'重新下载本机原包':'下载评审包'}</button>
        <label>复核评审包<input aria-label="复核评审包" disabled={busy} type="file" accept=".zip" onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void run(f)}}/></label>
        <small>本机原包 SHA-256　{result.sha256.slice(0,16)}…</small></div>
    </div>}
  </section>
}
