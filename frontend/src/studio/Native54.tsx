import {useState} from 'react'
import {Breakdown,type Contrast} from './Compare57'
import './native54.css'

type Counts={parts:number,pins:number,nets:number}
type Info={s54Original?:boolean,file:string,inputSHA256:string,counts:Counts,discardedFills:number,lanes:string,
 historical:null|{folder:string,supplement?:{airwires:number,nets:number,createdCN:string}}}
type Part={supplier:string,model:string}
type Report=({schema?:'CP54.1'}|Contrast)&{source:Info,targetFile:string,counts:Counts,boards:number,mainland:number,text:string,
 decision:'READY'|'OVER_BUDGET'|'KEEP',changes:{channel:number,before:string,after:string}[],
 bom:Record<string,[Part|null,Part|null]>,pins:Record<string,[string|null,string|null]>,
 sourcePrice:number,targetPrice:number,capUSD:number,headroom:number}
export type EditReceipt={report:Report,ticket:string,targetSHA256:string}
type Project={archive:string,file:string,sha256:string,edit54?:EditReceipt}
type Props<T extends Project>={p?:T,api:(body:object,path?:string)=>Promise<any>,
 wait:(flag:boolean)=>void,save:(name:string,b:Blob)=>void,apply:(before:T,after:T,n:number)=>void}
const sample='把CH1改成一级低通，把CH2改成一级低通'
const errors:Record<string,string>={
 RANGE57:'仅支持从三路回存件新增第四路。',EDIT57:'请选择支持的扩路或比价指令。',NO_OPTION57:'额定耐压或库存不满足条件。',PRICE54:'基准缺少价格或库存不足，暂停比较。',
 PROFILE54:'只支持 CostPilot 的 CP42 混合板。',DRIFT54:'设计内容与模板不同，已停止。请保留手工修改的原件。',
 FILL54:'铺铜缓存不完整，无法核对回存件。',SIZE54:'原文件与目标工程太大，请使用较小的 CP42 工程。',
 EDIT54:'这里只修改通道功能，例如“把CH2改成一级低通”。',BRAND54:'新方案不满足大陆品牌限制，未生成副本。',
 REPLAY54:'改板记录复核失败，请核对原回存件、新工程和记录。',STALE54:'预览已过期，请重新预览。',
 NO_CHANGE:'通道功能没有变化。',DUPLICATE_OR_RANGE:'通道重复或越界。',UNSUPPORTED_TEXT:'请明确通道和功能。'
}
const usd=(v:number)=>(v/10000).toFixed(4)
const infoText=(v:Counts)=>v.parts+' 件 · '+v.pins+' 脚 · '+v.nets+' 网'
function Diff({report:r}:{report:Report}){
 const gap=r.headroom
 return <div className="n54-diff">
 <div className="b30-bar"><b>{r.targetFile}</b><span>{infoText(r.counts)} · 大陆品牌 {r.mainland}/{r.counts.parts}</span></div>
 <div className="n54-changes">{r.changes.map(x=><span key={x.channel}><b>CH{x.channel}</b>　{x.before} → {x.after}</span>)}</div>
 <div className="n54-price"><div><small>{r.boards} 套 · 元件参考价（USD）</small><strong>{usd(r.sourcePrice)} → {usd(r.targetPrice)}</strong></div>
 <div className={gap<0?'n54-over':''}><small>预算 {usd(r.capUSD)} USD</small>
 <strong>{gap<0?'超出 ':'余量 '}{usd(Math.abs(gap))} USD</strong></div></div>
 {r.schema==='CP57.1'?<Breakdown r={r}/>:<p>功能已变，暂停降本比较。使用本地美元快照，整板实价未核实。</p>}
 {r.decision==='KEEP'&&<p>保留原设计，无需生成副本。</p>}
 <div className="rv-scroll"><table><thead><tr><th>位号</th><th>原料号</th><th>新料号</th><th>变更</th></tr></thead>
 <tbody>{Object.entries(r.bom).map(([ref,[a,b]])=><tr key={ref}><th>{ref}</th><td>{a?.supplier||'—'}</td>
 <td>{b?.supplier||'—'}</td><td>{!a?'新增':!b?'移除':'替换'}</td></tr>)}</tbody></table></div>
 <details><summary>查看 {Object.keys(r.pins).length} 处引脚变化</summary>
 <div className="n54-pins">{Object.entries(r.pins).map(([k,[a,b]])=><code key={k}>{k}　{a||'—'} → {b||'—'}</code>)}</div></details>
 <p>新版需在嘉立创重新铺铜并检查原理图与 PCB。不会继承旧版 DRC 结果。</p></div>
}

export function Native54<T extends Project>({p,api,wait,save,apply}:Props<T>){
 const [src,setSrc]=useState<{archive:string,info:Info}>(),[text,setText]=useState('')
 const [mode,setMode]=useState(''),[rating,setRating]=useState(75)
 const [boards,setBoards]=useState('100'),[cap,setCap]=useState('14')
 const [plan,show]=useState<{report:Report,ticket:string}>(),[err,warn]=useState(''),[matched,match]=useState<Report>()
 const reset=()=>{show(undefined);match(undefined);warn('')}
 const valid=/^[1-9][0-9]{0,3}$|^10000$/.test(boards)&&/^(0|[1-9][0-9]{0,6})(\.[0-9]{1,4})?$/.test(cap)&&Number(cap)>0
 const call=(q:object)=>api({op:'native54',...q},'/api/studio/reopen')
 async function run(task:()=>Promise<void>){
  reset();wait(true)
  try{await task()}catch(e){warn(errors[(e as Error).message]||'无法核对文件或指令，请检查工程和输入内容。')}
  finally{wait(false)}
 }
 function upload(name:string,ext:string,action:(f:File)=>Promise<void>){
  return <label className="b30-file">{name}<input type="file" aria-label={name} accept={ext} onChange={e=>{
   const f=e.target.files?.[0];e.target.value='';if(f)return run(()=>action(f))
  }}/></label>
 }
 async function inspect(f:File){
  setSrc(undefined);setText('');setMode('');setRating(75)
  if(f.size>720000)throw Error('SIZE54')
  let data=''
  for(const b of new Uint8Array(await f.arrayBuffer()))data+=String.fromCharCode(b)
  const archive=btoa(data)
  const res=await call({action:'inspect',source:archive})
  if(res.status!=='INSPECTED'||res.info.design!=='MATCH')throw Error('DRIFT54')
  setSrc({archive,info:res.info})
 }
 function edit(confirm=false){
  if(!src||!valid)return
  return run(async()=>{
   const res=await call({action:confirm?'confirm':'preview',source:src.archive,text:mode||text,
    ...(mode?{op:'native57',minRating:rating}:{}),
    boards:Number(boards),capUSD:Math.round(Number(cap)*10000),...(confirm?{ticket:plan?.ticket}:{})})
   if(!confirm&&res.status==='PREVIEW'&&res.report.source.inputSHA256===src.info.inputSHA256)show(res)
   else if(confirm&&res.status==='GENERATED'&&res.receipt.ticket===plan?.ticket&&
    res.receipt.targetSHA256===res.project.sha256&&res.receipt.report.source.inputSHA256===src.info.inputSHA256){
     apply(res.previous,{...res.project,edit54:res.receipt},Number(boards))
   }else throw Error('STALE54')
  })
 }
 async function replay(f:File){
  if(!p||!src||f.size>64000)throw Error('REPLAY54')
  const raw=await f.text()
  let modern=false
  try{modern=JSON.parse(raw.replace(/^\uFEFF/,'')).report?.schema==='CP57.1'}catch{throw Error('REPLAY54')}
  const q={action:'replay',source:src.archive,archive:p.archive,raw,...(modern?{op:'native57'}:{})}
  if(new Blob([JSON.stringify(q)]).size>1079900)throw Error('SIZE54')
  const result=await call(q)
  if(result.status!=='MATCH'||result.sha256!==p.sha256)throw Error('REPLAY54')
  match(result.report)
 }
 const info=src?.info
 const receipt=p?.edit54
 return <details className="n54" open={receipt?true:undefined}>
 <summary>嘉立创回存改板 <small>CP42 · 保留原文件</small></summary>
 {receipt&&p&&<div className="n54-saved"><b>已生成副本 · {p.file}</b>
 <p>原回存件未改动。可撤销到重建的原设计，或重做回到副本。新版原生 DRC 待验。</p>
 <div className="b30-bar">
 <button className="cp-primary" onClick={()=>save(p.file,new Blob([Uint8Array.from(atob(p.archive),c=>c.charCodeAt(0))]))}>下载改板工程</button>
 <button onClick={()=>save((receipt.report.schema==='CP57.1'?'S57_':'S54_')+p.file+'_edit.json',new Blob([JSON.stringify(receipt,null,2)],{type:'application/json'}))}>导出改板记录</button>
 </div><details><summary>本次变更明细</summary><Diff report={receipt.report}/></details></div>}
 <p>选择嘉立创保存的 CP42 文件。只接收与模板一致的设计。重新生成时不保留图片、编辑历史和铺铜缓存。</p>
 {upload('核对嘉立创回存件','.epro2',inspect)}
 {info&&<><div className="n54-source"><b>设计一致 · {info.file}</b>　{infoText(info.counts)}
 <p>重建时移除 {info.discardedFills} 处铺铜缓存。{info.s54Original?'S54 原件匹配，历史双轮 DRC 各 126 项、0 问题、7 网、0 飞线。':info.historical?.supplement?'S51 原件匹配，历史两轮 DRC 各 126 项、0 问题。后续补证 8 网、0 飞线。':'当前回存文件没有对应的历史验收记录。'}</p></div>
 {p&&<div className="n54-verify"><p>核对已打开的 {p.file} 与上方原回存件</p>
 {upload('复核改板记录','.json',replay)}
 {matched&&<><p role="status"><b>改板记录匹配 · 原件、新版与预算已复核</b></p><Diff report={matched}/></>}</div>}
 <div className="b30-bar"><b>选择任务</b>
 <button aria-pressed={!mode} onClick={()=>{reset();setMode('')}}>修改已有通道</button>
 <button aria-pressed={mode==='保持功能比价'} onClick={()=>{reset();setMode('保持功能比价')}}>保持功能比价</button>
 {info.lanes.length===3&&<button aria-pressed={mode.startsWith('新增')} onClick={()=>{reset();setMode('新增第四路两级低通')}}>新增第四路</button>}</div>
 {mode?<div className="b30-bar">
 {mode.startsWith('新增')&&<label>CH4 <select aria-label="新增通道功能" value={mode} onChange={e=>{reset();setMode(e.target.value)}}>
 {['两级低通','一级低通','二分压','红灯'].map(v=><option key={v} value={'新增第四路'+v}>{v}</option>)}</select></label>}
 <label>电阻最低额定耐压 <select aria-label="最低额定耐压" value={rating} onChange={e=>{reset();setRating(Number(e.target.value))}}>
 <option value={75}>75 V</option><option value={50}>50 V · 允许较低耐压</option></select></label>
 <small>仅试算大陆品牌。限电阻规格，与板上工作电压分开。</small></div>:<>
 <div className="b30-bar"><b>修改通道</b><button onClick={()=>{reset();setText(sample)}}>前两路改一级低通</button>
 <button onClick={()=>{reset();setText('把CH2改成两级低通')}}>第二路改两级低通</button></div>
 <textarea rows={2} maxLength={240} aria-label="回存改板指令" placeholder="把CH2改成一级低通" value={text}
 onChange={e=>{reset();setText(e.target.value)}}/></> }
 <div className="b30-bar">
 <label>套数 <input aria-label="回存套数" inputMode="numeric" value={boards} onChange={e=>{reset();setBoards(e.target.value)}}/></label>
 <label>元件上限（USD） <input aria-label="回存元件上限" inputMode="decimal" value={cap} onChange={e=>{reset();setCap(e.target.value)}}/></label>
 <button disabled={!valid||(!mode&&!text.trim())} onClick={()=>edit()}>预览回存改板</button></div>
 {!valid&&<p>请输入 1–10000 套和正数预算，最多四位小数。</p>}
 {plan&&<><Diff report={plan.report}/>{plan.report.decision==='READY'&&
 <button className="cp-primary" onClick={()=>edit(true)}>确认生成改板副本</button>}</>}
 </>}
 {err&&<p role="alert">{err}</p>}
 </details>
}
