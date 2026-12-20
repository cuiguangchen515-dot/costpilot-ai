import {NetlistNotice} from './NetlistNotice'
import {useRef,useState} from 'react'
import {checkErc,type Location,type Scenario} from './erc'
import {readNetlist,type Reading,type Plan} from './tel'
import type {Composition} from './Connections'

type Props={pages:Plan[];composition:Composition;projectId:string
  locate:(where:Location,origin:string)=>void;save:(name:string,body:string,type:string)=>void}
const scenarios:Record<Scenario,string>={OPEN:'供电脚漏接',SHORT:'电源与地短接',CONFLICT:'输出并接',WRONG:'电容错网'}
export function ErcPanel({pages,composition,projectId,locate,save}:Props){
  const [mode,setMode]=useState<'PLAN'|'TEL'|'DEMO'>('PLAN')
  const [demo,setDemo]=useState<Scenario>('OPEN')
  const [page,setPage]=useState(1)
  const [reading,setReading]=useState<Reading|undefined>()
  const [loading,setLoading]=useState(false)
  const seq=useRef(0)
  async function choose(file?:File){
    const key=++seq.current
    setReading(undefined);setLoading(!!file)
    if(!file)return
    const r=await readNetlist(file)
    if(seq.current===key){setReading(r);setLoading(false)}
  }
  const r=mode==='TEL'?(reading?checkErc(pages,{kind:'TEL',reading,page},projectId):null)
    :checkErc(pages,{kind:'PLAN',model:composition,demo:mode==='DEMO'?demo:undefined},projectId)
  const origin=mode==='DEMO'?'故障示例':mode==='TEL'?(reading?.format==='JLCEDA'?'嘉立创原生网表':'单页网表'):'当前方案'
  return <section className="s38">
    <div className="s34-bar"><h2>电气规则检查</h2>
      <button aria-pressed={mode==='PLAN'} onClick={()=>setMode('PLAN')}>当前方案</button>
      <button aria-pressed={mode==='TEL'} onClick={()=>setMode('TEL')}>单页网表</button>
      <button aria-pressed={mode==='DEMO'} onClick={()=>setMode('DEMO')}>故障示例</button>
    </div>
    {mode==='PLAN'&&<p>自动检查已应用的连接。共用输入和地线须在「模块连接」中声明。切换排版、应用连接或撤销后自动更新。</p>}
    {mode==='DEMO'&&<><p className="s38-note">模拟故障只作用于副本。定位会打开原方案，原图和 BOM 保持不变。</p>
      <div className="s34-bar">{(Object.keys(scenarios) as Scenario[]).map(k=>
        <button key={k} aria-pressed={demo===k} disabled={k==='CONFLICT'&&pages.length<2}
          onClick={()=>setDemo(k)}>{scenarios[k]}</button>)}</div></>}
    {mode==='TEL'&&<>
      <p>按所选图页的引脚约定检查单页 .enet、原生网表 JSON 或旧 .tel。切换图页会清空文件。位号和引脚角色取自对应模板，阻容值请在「网表核验」另查。</p>
      <div className="s34-bar"><select aria-label="对照图页" value={page} onChange={e=>{setPage(+e.target.value);void choose()}}>
        {pages.map((p,i)=><option key={i} value={i+1}>P{i+1}　{p.profile}</option>)}</select>
        <div className="s37-picker"><label>选择网表<input type="file" accept=".enet,.json,.tel" aria-label="规则检查网表"
          onChange={e=>{const f=e.currentTarget.files?.[0];e.currentTarget.value='';if(f)void choose(f)}}/></label></div>
        {(reading||loading)&&<button onClick={()=>void choose()}>清除网表</button>}
        <span>{loading?'读取中':reading?.filename??'未选择文件'}</span>
      </div>
      <NetlistNotice file={reading}/></>}
    {r&&<>
      <div role="status" className="s38-result" data-status={r.status}>
        <strong>{origin}　·　{r.reason??(r.issues.length?r.issues.length+' 项发现':'未发现规则范围内的问题')}</strong>
        {r.observedPins!==null&&<div>{r.selected.length} 页　·　{r.netCount} 个网络　·　读取 {r.observedPins} / {r.expectedPins} 脚</div>}
      </div>
      {r.status==='NO_FINDINGS'&&<div className="s38-sheets">{r.sheets.map(s=><div key={s.page}>
        <strong>P{s.page}　{s.profile}</strong>
        <span>{s.scope==='single'?'单页输入':s.scope==='shared'?'共用输入和地线':'独立供电'}</span>
        <div>引脚　{s.observed} / {s.expected}</div><div>输出　{s.drivers.join(' · ')}</div>
      </div>)}</div>}
      {r.issues.slice(0,32).map((i,k)=><article key={k}>
        <div><code>{i.code}</code>　<b>{i.net}</b><p>{i.message}</p></div>
        <div>{i.points.map((x,j)=><button key={j} onClick={()=>locate(x,origin)}>定位 P{x.page}.{x.pin} ↗</button>)}</div>
      </article>)}
      {r.issues.length>32&&<p>仅显示前 32 项，完整列表见导出报告。</p>}
      <footer><span>{mode==='DEMO'?'仅供测试，报告标记为 SIMULATED。':'请保留原文件。'}</span>
        <button onClick={()=>save('S38-'+r.source+(r.scenario?'-'+r.scenario:'')+'.json',JSON.stringify(r,null,2),'application/json')}>导出规则报告</button></footer>
    </>}
    <details open><summary>检查范围与限制</summary>
      <p>仅覆盖 3V3、1V8 和 555 模板的连接关系。检查漏接、错网、重复和单脚网络、电源与地直连、输出冲突和未声明跨页连接。稳压器同一输出的两个引脚允许同网。</p>
      <p>未知网名按模板差异报告。未验证型号、电压、负载、实物接线或原生 ERC / DRC。即使连接无异常，仍需核验器件参数与网表来源。</p>
    </details>
  </section>
}
