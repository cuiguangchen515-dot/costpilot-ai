import {useRef,useState,useMemo} from 'react'
import {compare,examples} from './compare88'
type Input={name:string,raw:string}
type Result=ReturnType<typeof compare>
function download(name:string,text:string,mime='application/json'){
 const a=document.createElement('a')
 a.download=name
 a.href=URL.createObjectURL(new Blob([text],{type:mime}))
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),4000)
}
function csv(data:Result['rows']){
 function cell(value:string){
  const safe=/^[\s\u0000-\u001f]*[=+@-]/.test(value)?"'"+value:value
  return '"'+safe.split('"').join('""')+'"'
 }
 return '\ufeff'+['Designator,Value,Footprint',...data.map(r=>[r.ref,r.value,r.footprint].map(cell).join(','))].join('\r\n')
}
function scanAll(){
 return Object.entries(examples).map(([name,d])=>{
  const r=compare(d.xml,JSON.stringify(d.enet),d.bindings)
  return {name,status:r.status,profile:r.profile,pins:r.total,matched:r.matched,issues:r.issues,
    expected:name==='ADC6'?'BLOCKED':'MATCH',release:false,nativeDRC:'UNKNOWN'}
 })
}
export function ComparePanel({board,jump}:{board:string,jump:(net:string)=>void}){
 const sample=examples[board]
 const [xml,setXml]=useState<Input>(),[enet,setEnet]=useState<Input>()
 const [batch,setBatch]=useState<ReturnType<typeof scanAll>>()
 const [limit,setLimit]=useState(6)
 const [message,setMessage]=useState(''),[busy,setBusy]=useState(false)
 const tick=useRef(0)
 const evaluated=useMemo(()=>{
  try{return {result:compare(xml?.raw??sample.xml,enet?.raw??JSON.stringify(sample.enet),xml?undefined:sample.bindings)}}
  catch(e){return {error:e instanceof SyntaxError?'文件内容不是有效 JSON':String(e).slice(0,180)}}
 },[xml,enet,sample])
 const data=busy?undefined:evaluated.result
 function reset(){
  tick.current++;setXml(undefined);setEnet(undefined);setLimit(6);setBusy(false);setMessage('');setBatch(undefined)
 }
 async function load(file:File,kind:string){
  const current=++tick.current
  setBusy(true);setLimit(6);setMessage('本机读取中…')
  try{
   if(!file.size||file.size>4000000)throw Error('文件为空或超过 4 MB')
   const raw=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())
   if(current!==tick.current)return
   const input={name:file.name,raw}
   if(kind==='xml')setXml(input);else setEnet(input)
   setMessage('')
  }catch{
   if(current!==tick.current)return
   const invalid={name:file.name+' · 读取失败',raw:''}
   if(kind==='xml')setXml(invalid);else setEnet(invalid)
   setMessage('读取失败，请使用 4 MB 以内的 UTF-8 原件。可恢复样例后重选。')
  }
  finally{if(current===tick.current)setBusy(false)}
 }
 const tag=xml&&enet?'两份自选文件':xml||enet?'样例与自选文件':board+' · 内置对照'
 const report={scope:'NETLIST_ONLY',mode:tag,xml:xml?.name??board+' 内置 XML',
  enet:enet?.name??board+' 内置 ENET',...data}
 const prefix=xml?'Custom':board
 return <section className="cp-check" aria-label="网表对照">
  <div className="x-bar"><div><small>离线工具　/　{tag}</small><h2>网表对照</h2></div>
  <div className="x-tools"><button onClick={reset}>恢复样例</button><button onClick={()=>setBatch(scanAll())}>检查七组样例</button></div></div>
  <div className="cp-files">{['xml','enet'].map((k,i)=><label key={k}>
   <b>{i?'嘉立创 · ENET':'KiCad · XML'}</b>
   <span>{i?(enet?.name??(sample.source==='PCB_LIKE'?'内置 PCB 特征网表':'内置原理图网表')):(xml?.name??'内置 KiCad 网表')}</span>
   <input title={i?'选择嘉立创网表':'选择 KiCad XML'} type="file" aria-label={i?'选择嘉立创网表':'选择 KiCad XML'} disabled={busy} accept={'.'+k} onChange={e=>{
    const f=e.target.files?.[0];e.target.value='';if(f)void load(f,k)
   }}/></label>)}</div>
  <p>文件仅在本机处理。支持单页 XML 和含 Origin Footprint 的专业版网表。对照自己的设计时，请同时选择两份文件。XML 网名仅去掉一个起始斜杠。切换样例会清空所选文件。</p>
  {!data?<p role="alert">{busy?message:'BLOCKED　'+(message||evaluated.error)}</p>:
  <><div className="cp-summary" data-result={data.status}>
   <strong>{data.status==='MATCH'?'MATCH · 对照项一致':'BLOCKED · 需核对'}</strong>
   <span>引脚网络 <b>{data.matched}/{data.total}</b></span>
   <span>器件 <b>{data.actualParts}/{data.parts}</b></span>
   <span>差异 <b>{data.issues.length}</b></span></div>
   {data.profile!=='SCH_FIELDS_PRESENT'&&<p className="cp-warn">{data.profile==='PCB_LIKE'?'检测到 PCB 网表特征。':'原理图字段不完整。'}缺少 Symbol 的器件有 {data.missingSymbols} 个，缺少 Channel ID 的有 {data.missingChannels} 个。请保留原有记录。</p>}
   {!!data.issues.length&&<div className="cp-diffs">{data.issues.slice(0,limit).map((v,i)=><div key={i}>
    <b>{v.key}</b><span>{v.code}</span><span>{v.want} → {v.got}</span>
    {!xml&&v.code==='PIN_NET'&&<button onClick={()=>jump(v.want)}>高亮预期网络</button>}</div>)}
    {limit<data.issues.length&&<button onClick={()=>setLimit(limit+30)}>显示更多差异</button>}</div>}
   <div className="x-tools"><button onClick={()=>download(prefix+'_comparison.json',JSON.stringify(report,null,2))}>导出对照 JSON</button>
    <button onClick={()=>download(prefix+'_xml_parts.csv',csv(data.rows),'text/csv;charset=utf-8')}>导出 XML 器件清单</button></div>
   <p>{xml?'自选 XML 只比对位号、型号、原始封装和引脚网络，未验证模板绑定。':'内置 XML 另核对样例器件绑定及通道。'}清单由 XML 派生。结果不证明项目身份、PCB 层数、网页 DRC 或原生 BOM 验收。</p></>}
  {batch&&<div className="cp-batch"><div className="x-bar"><b>独立样例复算 · {batch.filter(r=>r.status==='MATCH').length}/7 匹配</b>
   <button onClick={()=>download('CostPilot_S88_samples.json',JSON.stringify({scope:'DERIVED_SAMPLES',release:false,batch},null,2))}>导出七组结果</button></div>
   {batch.map(r=><div key={r.name}><b>{r.name}</b><span>{r.matched}/{r.pins} 脚</span><span>{r.status}</span></div>)}
   <p>仅使用内置的精简样例。ADC6 保留了上一轮 PCB 网表特征，预期拦截。</p></div>}
 </section>
}
