import {NetlistNotice} from './NetlistNotice'
import {useState} from 'react'
import {audit,readNetlist,type Plan,type Reading,type Report} from './tel'

declare global {interface Window {s37?:Report|null}}
type Slot = {pending?:File; reading?:Reading}
type Props={pages:Plan[];projectId:string;locate:(page:number,net:string)=>void;save:(name:string,data:string,type:string)=>void}
const statusText:Record<string,string>={MATCH:'匹配',MISMATCH:'有差异',UNREADABLE:'无法核验',MISSING:'未选文件',REVIEW:'待复核',BLOCKED:'未通过'}
const labels={pins:'引脚网络',refs:'位号',values:'阻容值'}
const keys=['pins','refs','values'] as const

export function TelCheck({pages,projectId,locate,save}:Props){
  const [slots,setSlots]=useState<Record<number,Slot>>({})
  const [history,setHistory]=useState(false)
  const archive=window.s37?.projectId===projectId?window.s37:null
  const report=history&&archive?archive:audit(pages,pages.map((_,i)=>slots[i]?.reading),projectId,'LOCAL')
  const busy=!history&&Object.values(slots).some(x=>x.pending)
  async function choose(i:number,file?:File){
    setSlots(old=>({...old,[i]:{pending:file}}))
    if(!file)return
    const reading=await readNetlist(file)
    setSlots(old=>old[i]?.pending===file?{...old,[i]:{reading}}:old)
  }
  function download(){
    const name=history?'S37-S33-history.json':'S37-local-check.json'
    save(name,JSON.stringify(report,null,2),'application/json')
  }
  return <section className="s37">
    <div className="s34-bar"><h2>逐页网表核验</h2>
      {archive&&<><button aria-pressed={!history} onClick={()=>setHistory(false)}>本次文件</button>
        <button aria-pressed={history} onClick={()=>setHistory(true)}>查看 S3.3 回放</button></>}</div>
    <p>{history?'历史记录 · S3.3 首批回传的静态核验结果。仅供复盘，不计入本次文件。':'优先选择嘉立创专业版单页 .enet，也支持原生网表 JSON 和旧 .tel。文件仅在本机读取，刷新后清空。'}</p>
    <div className="s37-summary" role="status" data-result={busy?'':report.status}>
      <strong>{busy?'正在读取':statusText[report.status]}　·　{report.matched} / {pages.length} 页内容匹配</strong>
      <span>{report.sheets.some(s=>s.duplicates.length)?'检测到相同文件，请核对来源。':'逐项比对引脚网络、位号和阻容值。'}</span>
    </div>
    <div className="s37-pages">{report.sheets.map((sheet,i)=>{
      const {checks,evidence}=sheet
      const pending=!history&&slots[i]?.pending
      const mismatches=checks?keys.flatMap(k=>checks[k].issues.map(item=>({...item,k}))):[]
      return <article key={i}>
        <div className="s34-bar"><h3>P{sheet.page}　{sheet.profile}</h3>
          <b data-result={sheet.status}>{pending?'读取中':statusText[sheet.status]}</b></div>
        {!history&&<div className="s37-picker">
          <label>选择网表<input type="file" aria-label={'P'+sheet.page+' 网表'} accept=".enet,.json,.tel" onChange={e=>{
            const file=e.currentTarget.files?.[0];e.currentTarget.value='';if(file)void choose(i,file)
          }}/></label>
          {(pending||evidence)&&<button onClick={()=>choose(i)}>移除</button>}
        </div>}
        {pending&&<p>{pending.name}</p>}
        {!history&&<NetlistNotice file={slots[i]?.reading}/>}
        {evidence&&<details><summary>{evidence.filename} · {evidence.bytes} B</summary>
          <code>SHA-256　{evidence.sha256??'不可用，请复核文件来源'}</code></details>}
        {evidence&&!evidence.sha256&&<p className="s37-note">无法计算指纹，不能排除重复文件。</p>}
        {!!sheet.duplicates.length&&<p className="s37-note">与 {sheet.duplicates.map(n=>'P'+n).join('、')} 文件指纹相同</p>}
        {sheet.error&&<p role="alert">{sheet.error}</p>}
        {checks&&<div className="s37-stats">{keys.map(k=><div key={k} data-result={checks[k].issues.length?'MISMATCH':'MATCH'}>
          {labels[k]}<strong>{checks[k].matched} / {checks[k].total}</strong></div>)}</div>}
        {mismatches.length>24&&<p className="s37-note">共 {mismatches.length} 项差异，仅显示前 24 项。导出报告可查看全部。</p>}
        {mismatches.slice(0,24).map(({k,key,expected,actual})=><div className="s37-issue" key={k+key}>
          <b>{labels[k]}　{key}</b>
          <div>方案 {expected??'无此项'}　·　文件 {actual??'缺失'}</div>
          {k==='pins'&&expected&&<button onClick={()=>locate(sheet.page,expected)}>定位 {expected} ↗</button>}
        </div>)}
        <button onClick={()=>locate(sheet.page,'')}>查看 P{sheet.page} 图纸 ↗</button>
      </article>
    })}</div>
    <p>数量按方案项统计，多余项单列。内容匹配不证明文件来源、芯片型号、封装或跨页连接正确。未执行原生 ERC / DRC。</p>
    <footer><span>报告仅含核验结果和文件信息，请另存原件。</span>
      {!history&&<button onClick={()=>setSlots({})}>清空本次文件</button>}
      <button disabled={busy} onClick={download}>{history?'导出历史报告':'导出本次报告'}</button></footer>
  </section>
}
