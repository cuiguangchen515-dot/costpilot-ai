import {useState,useRef,useEffect} from 'react'
import './intake.css'

type Doc={name:string,sha:string,role:string,rows:[string,string][],annotation:string,warnings:string[]}
type Project={name:string,note:string,docs:Doc[],answers:Record<string,string>,ack:boolean}
type Hit={source:string,id:string,at:string,value:string,quote:string}
type Config={roles:string[],required:string[],fields:Record<string,[string,string]>,ai:boolean}
type Review={defaults:Record<string,string>,values:Record<string,string>,questions:Record<string,string>,
  conflicts:Record<string,string>,evidence:Record<string,Hit[]>,notices:string[],needsDrawing:boolean,
  drawing:{source:string,at:string,quote:string,labels:string[]}[],
  parts:{source:string,at:string,ref:string,model:string,quantity:string,package:string}[],
  limits:{source:string,at:string,quote:string}[]}
type Suggestion={field:string,value:string,quote:string}
type Response={doc:Doc,project:Project,review:Review,file:object,proposals:Suggestion[],followup:string[]}
const empty=():Project=>({name:'',note:'',docs:[],answers:{},ack:false})
const example='设计一块温湿度采集板，主控 ESP32-S3，USB-C 5V 供电，接口 I2C、OLED，尺寸不超过 50×40 mm，双层板，100 套，国产优先，单板预算 35 元。'
async function request(body:object){
  const encoded=JSON.stringify(body)
  if(new Blob([encoded]).size>24000000)throw Error('内容过大，请拆分资料。')
  const res=await fetch('/api/intake',{method:'POST',headers:{'Content-Type':'application/json','X-CostPilot':'s9'},body:encoded})
  if(!res.ok)throw Error('本地服务不可用，请检查启动窗口。')
  const r=await res.json()
  if(r.status!=='OK'||r.release!==false)throw Error(r.reason||'资料处理失败')
  return r
}
function base64(file:File){
  return new Promise<string>((yes,no)=>{const r=new FileReader()
    r.onload=()=>yes(String(r.result).split(',')[1]);r.onerror=()=>no(Error('文件读取失败'));r.readAsDataURL(file)})
}
function Drawing({src,onMark}:{src:string,onMark:(s:string)=>void}){
  const [pin,setPin]=useState(''), [word,setWord]=useState('')
  return <div className="ci-drawing">
    <img src={src} alt="客户图纸预览，点击选择标记位置" onClick={e=>{
      const b=e.currentTarget.getBoundingClientRect()
      setPin(Math.round((e.clientX-b.left)/b.width*100)+'% / '+Math.round((e.clientY-b.top)/b.height*100)+'%')
    }}/>
    <p>{pin?'已选位置（左 / 上） '+pin:'点图选择位置，补充元件、极性或连接。'}</p>
    <div className="ci-inline"><input value={word} maxLength={180} onChange={e=>setWord(e.target.value)} placeholder="例如 U1 的 PA2 接 R3.2"/>
    <button className="cp-outline" disabled={!word.trim()} onClick={()=>{onMark((pin?'['+pin+'] ':'')+word);setWord('');setPin('')}}>添加标注</button></div>
  </div>
}
export function Intake({save,onPlan}:{onPlan?:(file:object)=>void,save:(name:string,b:Blob)=>void}){
  const [p,set]=useState<Project>(empty),[config,C]=useState<Config>()
  const [review,R]=useState<Review>(), [busy,B]=useState(''),[msg,M]=useState(''),[err,E]=useState('')
  const [selected,S]=useState(''),[search,Q]=useState(''),[focus,F]=useState(''),[dirty,D]=useState(false)
  const [prompt,P]=useState(''),[consent,A]=useState(false),[advice,V]=useState<Suggestion[]>([]),[ask,G]=useState<string[]>([])
  const [tab,T]=useState('fields'),[drop,H]=useState(false),[retry,Y]=useState(0)
  const files=useRef<HTMLInputElement>(null),open=useRef<HTMLInputElement>(null)
  const images=useRef<Record<string,string>>({})
  const resetImages=()=>{Object.values(images.current).forEach(x=>URL.revokeObjectURL(x));images.current={}}
  useEffect(()=>()=>resetImages(),[])
  useEffect(()=>{request({op:'config'}).then(C).catch(e=>E(e.message))},[])
  useEffect(()=>{if(!dirty)return
    const stop=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=''}
    window.addEventListener('beforeunload',stop);return()=>window.removeEventListener('beforeunload',stop)},[dirty])
  useEffect(()=>{
    let alive=true
    const timer=setTimeout(()=>request({op:'review',project:p}).then(r=>{if(alive)R(r.review)}).catch(e=>{if(alive)E(e.message)}),240)
    return()=>{alive=false;clearTimeout(timer)}
  },[p,retry])
  function update(patch:Partial<Project>,source=false){
    const next={...p,...patch,ack:false}
    if(source){
      next.answers={}
      V([]);G([]);P('');A(false)
      if(Object.keys(p.answers).length)M('资料来源变化，已撤销旧答案。请重新核对。')
    }else M('')
    R(undefined);E('');D(true);set(next)
  }
  function safeSource(){
    return !Object.keys(p.answers).length||window.confirm('变更资料会清除已填写的核对答案。继续吗？')
  }
  function docChange(doc:Doc,patch:Partial<Doc>){
    if(safeSource())update({docs:p.docs.map(d=>d===doc?{...doc,...patch}:d)},true)
  }
  function clear(){
    if(dirty&&!window.confirm('当前项目还有未保存的编辑。新建会清空本页，继续吗？'))return
    resetImages();set(empty());S('');Q('');D(false);E('');M('');T('fields');P('');V([]);A(false);G([]);R(undefined);L(undefined);F('')
  }
  function answer(k:string,v?:string){
    const a={...p.answers}
    if(v===undefined)delete a[k];else a[k]=v
    update({answers:a})
  }
  async function upload(list:File[]){
    if(busy||!list.length)return
    E('');M('')
    if(list.some(x=>x.name.endsWith('.cpbrief.json'))){E('项目快照请用右上方的「打开项目」。');return}
    const docs=p.docs.slice(),errors:string[]=[]
    let sel='',added=0
    if(list.length>20){E('请一次选择不超过 20 个文件。');return}
    if(!safeSource())return
    try{
      for(const f of list){
        B('正在读取 '+f.name)
        try{
          if(f.size>16*1024*1024)throw Error('超过 16 MB')
          if(docs.length>=20)throw Error('一个项目最多 20 份资料')
          const d:Doc=(await request({op:'read',name:f.name,data:await base64(f)})).doc
          if(docs.some(x=>x.sha===d.sha))throw Error('内容重复，已跳过')
          if([...docs,d].reduce((n,a)=>n+a.rows.reduce((t,row)=>t+row[0].length+row[1].length,0),0)>700000)
            throw Error('提取总量超过 70 万字，请分项目整理')
          if(/\.(png|jpe?g|bmp)$/i.test(f.name))images.current[d.sha]=URL.createObjectURL(f)
          docs.push(d);added++;sel=d.sha
        }catch(e){errors.push(f.name+' · '+(e as Error).message)}
      }
      if(added){update({docs},true);S(sel);Q('');M('已导入 '+added+' 份资料。请核对用途及原文。')}
      E(errors.join('\n'))
    }finally{B('')}
  }
  async function restore(f:File){
    if(dirty&&!window.confirm('打开项目将替换未保存的内容。继续吗？'))return
    B('读取快照');E('')
    try{
      if(f.size>24000000)throw Error('快照太大')
      const r:Response=await request({op:'open',file:JSON.parse(await f.text())})
      resetImages();S(r.project.docs[0]?.sha||'');set(r.project);R(r.review);Q('');T('fields');P('');V([]);G([]);A(false);D(false);F('')
      M('项目已重开。已恢复提取文字与标注，原始图片需重新关联。')
    }catch{E('无法打开。请选择原样保存的 .cpbrief.json。当前项目已保留。')}finally{B('')}
  }
  async function download(op:'save'|'confirm',readable=false,go=false){
    B('正在整理文件');E('')
    try{
      const r:Response=await request({op,project:p})
      const name=(p.name.trim()||'未命名项目').replace(/[^\w\u4e00-\u9fff-]+/g,'_')
      if(go&&onPlan){onPlan(r.file);return}
      if(readable && review && config){
        const lines=[p.name+'  ·  项目需求确认单','用于方案讨论，尚未完成电路设计与生产验证。','',
          ...Object.entries(config.fields).map(([k,[title]])=>title+'　'+(review.values[k]||'未指定')+(k in p.answers?'（人工填写）':'')),
          '', '原始说明',p.note,'','资料索引',...p.docs.map(d=>d.role+'　'+d.name+'　'+d.sha+(d.role!=='仅存档'&&d.annotation?'\n'+d.annotation:'')),
          '', '分歧核对',...Object.keys(review.conflicts).map(k=>config.fields[k][0]+'　'+review.values[k]),
          '', '物料明细',...review.parts.map(x=>[x.ref,x.model,x.quantity,x.package,x.source,x.at].join('　')),
          '', '复核提示',...review.notices, '', '来源',...Object.entries(review.evidence).flatMap(([k,items])=>items.map(x=>config.fields[k][0]+'　'+x.source+'　'+x.at+'　'+x.quote))]
        save('CP_'+name+'_需求确认单.txt',new Blob(['\ufeff'+lines.join('\r\n')],{type:'text/plain;charset=utf-8'}))
        M('已请求下载文字版需求确认单。');return
      }
      save('CP_'+name+(op==='save'?'.cpbrief':'.design')+'.json',new Blob([JSON.stringify(r.file)],{type:'application/json'}))
      if(op==='save')D(false)
      M(op==='save'?'已请求下载项目快照，建议与原始资料一起存放。':'已导出设计输入。可用于下一步方案设计，尚未生成 PCB。')
    }catch(e){E((e as Error).message)}finally{B('')}
  }
  async function ai(){
    E('');B('DeepSeek 正在整理摘录')
    try{
      const r:Response=await request({op:'assist',text:prompt,consent})
      V(r.proposals);G(r.followup);M('模型建议需逐条核对后采用。')
    }catch(e){E((e as Error).message)}finally{A(false);B('')}
  }
  const doc=p.docs.find(d=>d.sha===selected)
  const rows=doc?.rows.filter(row=>row.join(' ').toLowerCase().includes(search.toLowerCase()))||[]
  const [stable,L]=useState<Review>()
  useEffect(()=>{if(review)L(review)},[review])
  const result=review||stable
  const keys=Object.keys(config?.fields||{})
  const issues=Object.keys(result?.questions||{})
  const ready=!!review&&!!config&&!issues.length&&!review.needsDrawing&&!!p.name.trim()
  const suggestions=Object.keys(result?.conflicts||{})
  function excerpt(){
    const lines=[p.note,...p.docs.filter(d=>d.role!=='仅存档').map(d=>'【'+d.role+'】\n'+d.rows.slice(0,60).map(r=>r[1]).join('\n')+'\n'+d.annotation)]
    P(lines.join('\n').slice(0,8000));A(false);V([]);G([])
  }
  return <section className="ci">
    <div className="ci-heading"><div><h2>项目需求书</h2><p>把手头的资料整理为一份可追溯的设计输入。</p></div>
    <div className="ci-inline"><button disabled={!!busy} onClick={clear}>新建</button>
      <button disabled={!!busy} className="cp-outline" onClick={()=>open.current?.click()}>打开项目</button>
      <input type="file" hidden ref={open} accept=".json" aria-label="打开需求快照" onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void restore(f)}}/>
      <button disabled={!!busy} className="cp-primary" onClick={()=>download('save')}>保存项目{dirty?' ·':''}</button>
    </div></div>
    {(busy||err||msg)&&<div className={'ci-banner'+(err?' ci-red':'')} role="status">{busy||[err,msg].filter(Boolean).join('\n')}</div>}
    <fieldset disabled={!!busy} className="ci-grid">
    <section className="ci-card">
      <div className="ci-section"><b>项目与资料</b><span>{p.docs.length} / 20</span></div>
      <label>项目名称<input maxLength={100} placeholder="例如 温室数据采集板" value={p.name} onChange={e=>update({name:e.target.value})}/></label>
      <div className="ci-section"><label htmlFor="ci-note">我的需求</label>
        {!p.note&&<button onClick={()=>{if(safeSource())update({note:example,name:p.name||'温湿度采集板'},true)}}>填入示例</button>}</div>
      <textarea id="ci-note" rows={5} maxLength={12000} value={p.note} placeholder="写下用途、主控、供电、接口、尺寸和预算。资料不完整也可以开始。"
        onChange={e=>{if(safeSource())update({note:e.target.value},true)}}/>
      <input hidden ref={files} type="file" aria-label="添加资料" multiple accept=".txt,.md,.markdown,.pdf,.docx,.xlsx,.csv,.tsv,.png,.jpeg,.jpg,.bmp,.epro2" onChange={e=>{const a=Array.from(e.target.files||[]);e.target.value='';void upload(a)}}/>
      <button className={'ci-drop'+(drop?' ci-over':'')} onDragOver={e=>{e.preventDefault();H(true)}} onDragLeave={()=>H(false)}
        onDrop={e=>{e.preventDefault();H(false);void upload(Array.from(e.dataTransfer.files))}} onClick={()=>files.current?.click()}>
        <strong>＋ 选择或拖入项目资料</strong><span>PDF · DOCX · XLSX · CSV · TXT · MD · 图片 · EPRO2</span>
        <small>单份 16 MB 以内，默认在本机处理</small></button>
      {p.docs.map(d=><div key={d.sha} className={'ci-doc'+(doc===d?' ci-on':'')}>
        <button className="ci-left" onClick={()=>{S(d.sha);Q('')}}>{d.name}<small>{d.rows.length} 行{d.warnings.length?' · 需复核':''}</small></button>
        <select aria-label={d.name+' 用途'} value={d.role} onChange={e=>docChange(d,{role:e.target.value})}>
          {(config?.roles||[d.role]).map(r=><option key={r}>{r}</option>)}</select>
        <button aria-label={'移除 '+d.name} onClick={()=>{if(safeSource()){update({docs:p.docs.filter(x=>x!==d)},true);if(d===doc)S('');URL.revokeObjectURL(images.current[d.sha]);delete images.current[d.sha]}}}>×</button></div>)}
      <p className="ci-help">只有「需求」原文和人工标注参与参数提取。手册、BOM、图纸和旧工程单独整理。变更资料会重置核对答案。</p>
      {doc&&<div className="ci-source" key={doc.sha}>
        <h3>{doc.name}</h3><small>SHA-256 · {doc.sha.slice(0,16)}…</small>
        {images.current[doc.sha]?<Drawing src={images.current[doc.sha]} onMark={s=>docChange(doc,{annotation:(doc.annotation+'\n'+s).trim().slice(0,6000)})}/>:
          doc.role==='图纸'&&/\.(png|jpe?g|bmp)$/i.test(doc.name)&&<label>关联原图（不更改资料）
            <input type="file" accept="image/png,image/jpeg,image/bmp" onChange={async e=>{
              const f=e.target.files?.[0];e.target.value=''
              if(!f||f.size>16777216)return
              const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await f.arrayBuffer())),x=>x.toString(16).padStart(2,'0')).join('')
              if(digest!==doc.sha){E('图片与原件指纹不同');return}
              images.current[digest]=URL.createObjectURL(f);E('');Y(x=>x+1)
            }}/></label>}
        <input placeholder="搜索原文、位号或网络" aria-label="搜索原文" value={search} onChange={e=>Q(e.target.value)}/>
        <div className="ci-lines">{rows.slice(0,160).map(([loc,s],i)=><div key={i}><small>{loc}</small>{s}</div>)}
          {rows.length>160&&<p>显示前 160 行，请搜索定位其余内容。</p>}{!rows.length&&<p>暂无匹配文字，请补充人工标注。</p>}</div>
        <label>{doc.role==='图纸'?'看图标注（必填）':'人工标注'}<textarea rows={3} maxLength={6000} value={doc.annotation} placeholder="例如 GPIO4 接 SDA，GPIO5 接 SCL" onChange={e=>docChange(doc,{annotation:e.target.value})}/></label>
      </div>}
    </section>
    <section className="ci-card">
      <div className="ci-section"><b>需求核对</b><span aria-live="polite">{review?(ready?'可以确认':!p.name.trim()?'请填写项目名称':review.needsDrawing?'待补充图纸标注':issues.length+' 项待答 · '+suggestions.length+' 处来源分歧'):'整理中…'}</span></div>
      <nav>{[['fields','设计参数'],['refs','物料与手册'],['ai','DeepSeek']].map(([k,s])=><button key={k} aria-pressed={tab===k} onClick={()=>T(k)}>{s}</button>)}</nav>
      {tab==='fields'&&config&&result&&<>
        {issues.length>0&&<div className="ci-next"><b>下一问</b> {result.questions[issues[0]]}
          <button onClick={()=>document.getElementById('ci-'+issues[0])?.focus()}>去填写</button></div>}
        <p className="ci-help">带 * 的内容需确认。选择「依据」可核查原文。留空的可选项不推断。</p>
        {keys.map(k=>{
          const items=result.evidence[k]||[], conflict=k in result.conflicts, manual=k in p.answers
          return <div key={k} className={'ci-field'+(result.questions[k]?' ci-warn':'')}>
          <div className="ci-section"><label htmlFor={'ci-'+k}>{config.fields[k][0]}{config.required.includes(k)?' *':''}</label>
          <span>{manual&&<button onClick={()=>answer(k)}>恢复提取</button>}
          {!!items.length&&<button onClick={()=>F(focus===k?'':k)}>{conflict?'分歧':'依据'} {items.length} {focus===k?'−':'＋'}</button>}</span></div>
          <input id={'ci-'+k} maxLength={2000} value={p.answers[k]??result.defaults[k]??''} placeholder={config.fields[k][1]} onChange={e=>answer(k,e.target.value)}/>
          {result.questions[k]&&<small>{result.questions[k]}</small>}
          {(focus===k||conflict&&!manual)&&<div className="ci-lines">{items.map((x,i)=><div key={i}>
            <small>{x.source} · {x.at}</small>{x.quote}
            <div className="ci-actions"><button onClick={()=>answer(k,x.value)}>采用 {x.value}</button>
            {x.id!=='note'&&<button onClick={()=>{S(x.id);Q('')}}>定位资料</button>}</div>
          </div>)}</div>}</div>
        })}
      </>}
      {tab==='refs'&&<div className="ci-refs">
        <h3>物料清单 · {result?.parts.length||0} 行</h3>
        {!result?.parts.length?<p>将表格用途设为 BOM。支持位号、型号、数量、封装等列。</p>:<div className="ci-lines">
          {result.parts.map((x,i)=><div key={i}><small>{x.source} · {x.at}</small><b>{x.ref} {x.model}</b>　{x.package} {x.quantity?'× '+x.quantity:''}</div>)}</div>}
        <h3>手册关键原文 · {result?.limits.length||0} 条</h3>
        <p>请对照原始表格和脚注，尤其注意工作范围与极限值。</p>
        <div className="ci-lines">{result?.limits.map((x,i)=><div key={i}><small>{x.source} · {x.at}</small>{x.quote}</div>)}</div>
        <h3>图纸标识线索 · {result?.drawing.length||0} 行</h3>
        <div className="ci-lines">{result?.drawing.map((x,i)=><div key={i}><small>{x.source} · {x.at} · 待核实</small><b>{x.labels.join(' · ')}</b>　{x.quote}</div>)}</div>
        <h3>旧工程只读摘要</h3>
        {p.docs.filter(d=>d.role==='旧工程').map(d=><button key={d.sha} onClick={()=>{S(d.sha);Q('')}}>{d.rows[0]?.[1]} · 查看网络</button>)}
      </div>}
      {tab==='ai'&&<div className="ci-refs">
        <h3>由 DeepSeek 辅助追问</h3>
        <p>{config?.ai?'只发送下方已预览的摘录，每次都需要授权。请先删去商业机密和个人信息。':'当前离线。要使用模型，请先关闭本地服务，按使用说明配置模型并运行 Start_AI.cmd。'}</p>
        <button onClick={excerpt}>整理摘录（最多 8000 字）</button>
        <textarea rows={8} aria-label="发送给模型的摘录" maxLength={8000} value={prompt} onChange={e=>{P(e.target.value);A(false);V([]);G([])}}/>
        <label><input type="checkbox" checked={consent} disabled={!config?.ai} onChange={e=>A(e.target.checked)}/> 同意仅将以上摘录发送至 DeepSeek，可能产生 API 费用。</label>
        <button className="cp-outline" disabled={!config?.ai||!consent||!prompt.trim()} onClick={ai}>发送一次</button>
        {advice.map((x,i)=><div className="ci-next" key={i}><small>引用 · {x.quote}</small><button onClick={()=>answer(x.field,x.value)}>采用 {config?.fields[x.field]?.[0]} · {x.value}</button></div>)}
        {ask.map((x,i)=><p key={i}>{x}</p>)}
      </div>}
      {!!result?.notices.length&&<div className="ci-next">{result.notices.map((s,i)=><p key={i}>{s}</p>)}</div>}
      <div className="ci-end">
        <label><input type="checkbox" disabled={!ready} checked={p.ack} onChange={e=>{set({...p,ack:e.target.checked});D(true)}}/> 我已核对原文、参数、分歧和图纸标注</label>
        {onPlan&&<button className="cp-primary" disabled={!ready||!p.ack} onClick={()=>download('confirm',false,true)}>生成三档电路方案 →</button>}
        <button className="cp-outline" disabled={!ready||!p.ack} onClick={()=>download('confirm')}>确认并导出设计输入</button>
        <button className="cp-outline" disabled={!ready||!p.ack} onClick={()=>download('confirm',true)}>下载文字版需求确认单</button>
        {(busy||err||msg)&&<p className={err?'ci-red':''}>{busy||err||msg}</p>}
        <p>{!p.name.trim()?'请填写项目名称。':result?.needsDrawing?'请先补充看图标注。':issues.length?'请在设计参数中回答待确认问题。':'导出结构化需求，不自动生成电路。'} 保存项目可用于下次续编。</p>
      </div>
    </section></fieldset>
  </section>
}
