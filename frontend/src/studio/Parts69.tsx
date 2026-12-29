import {useState} from 'react'
import './parts69.css'

type Props={api:(q:object,path?:string)=>Promise<any>,save:(name:string,data:Blob)=>void,
 family:string,archive:string,sha:string,boards:number}
type Row={ref:string,model:string,supplier:string,original:string}
type Line={refs:string[],need:number,orderQty?:number,threshold?:number,unit?:number,subtotal:number|null,reason?:string}
type Choice={id:string,mainland:number,amount:number|null,delta:number|null,rows:Row[],changes:Record<string,string>,lines:Record<string,Line>}
type Part={label:string,brandSource:string,region:string,specURL:string,model:string,package:string}
type Offer={moq:number,multiple:number,url?:string,cacheAge?:string,stockSnapshot:number}
type Data={file:string,sha256:string,boards:number,count:number,options:Choice[],parts:Record<string,Part>,
 lowest:string|null,mainlandLowest:string|null,book:{mode:string,currency:string,date:string|null,vendor:string,terms:string,offers:Record<string,Offer>}}
const money=(n?:number|null)=>n==null?'—':(n/10000).toFixed(4)
const errors:Record<string,string>={
 REPORT_FORMAT:'请选择本工作台导出的完整核价报告 JSON。',REPORT_SOURCE:'只支持公开参考价报告。含税报价请用原 CSV 重新核价。',
 REPORT_COUNT:'报告套数与当前套数不同，请核对套数。',REPORT_PROJECT:'工程文件不匹配，请重开导出这份报告时使用的原件。',
 REPORT_BOOK:'价格快照不同，请重新加载公开参考价。',REPORT_DIFF:'报告内容与本次复算不一致，请重新导出。',
 REPORT_CHOICE:'报告中的候选方案不在本次核价范围内。',
 TAX:'必须逐行声明含税 true。',MIXED_TERMS:'供应商、日期、条款或币种不同，无法合并。',DATE:'请使用有效的非未来日期 YYYY-MM-DD。',
 PART_BINDING:'料号或型号与工程及候选库不符。',TIERS:'请核对起订量、倍数和正数单价，阶梯需严格递增并覆盖起订量。',
 EVIDENCE:'缺少有效的凭证 SHA-256 格式。',TERMS:'请填写供应商、条款和 CNY。',CSV_SIZE:'CSV 为空或过大。',
 INTEGER:'库存、阶梯、数量及万分元单价应使用非负整数。',PARTS_BLOCKED:'请使用本工作台原样导出的 MCU 工程。'
}
function reviewCSV(o:Choice,d:Data){
 const rows=o.rows.map(v=>[v.ref,v.original,v.supplier,v.model,d.parts[v.supplier].label,
   d.boards,d.sha256,v.original===v.supplier?'KEEP':'REVIEW_REQUIRED'])
 return '\ufeff'+['ref,original,code,model,brand,boards,projectSHA256,review',...rows.map(r=>r.join(','))].join('\r\n')+'\r\n'
}
export function Parts69({api,save,archive,family,sha,boards}:Props){
 const [res,set]=useState<{report:Data,template:string}>()
 const [selected,pick]=useState(0)
 const [matched,mark]=useState('')
 const [busy,wait]=useState(false)
 const [error,warn]=useState('')
 const d=res?.report,o=d?.options[selected],book=d?.book
 const name=family+'_'+boards+'_'+sha.slice(0,8)
 const output=(suffix:string,text:string)=>save(name+suffix,new Blob([text],{type:suffix.endsWith('.csv')?'text/csv;charset=utf-8':'application/json'}))
 async function compare(file:File){
  if(busy)return
  wait(true);warn('');mark('')
  try{
   if(file.size>120000||file.size===0)throw Error('REPORT_FORMAT')
   const saved=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())
   const r=await api({op:'compare78',family,archive,boards,saved},'/api/studio/reopen')
   if(r.status!=='MATCHED'||r.report.sha256!==sha||r.report.boards!==boards||r.report.book.mode!=='REFERENCE')throw Error('REPORT_DIFF')
   const index=r.report.options.findIndex((v:Choice)=>v.id===r.selected)
   if(index<0)throw Error('REPORT_CHOICE')
   set(r);pick(index);mark(r.selected)
  }catch(e){
   const k=e instanceof Error?e.message:''
   warn((errors[k]||'对照失败，请检查报告和本地服务。')+' 未写入旧报告，当前工程和核价结果未变。')
  }finally{wait(false)}
 }
 async function load(file?:File){
  if(busy)return
  wait(true);set(undefined);pick(0);warn('');mark('')
  try{
   if(file&&file.size>160000)throw Error('CSV_SIZE')
   const csv=file?new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()):null
   const r=await api({op:'parts69',family,archive,boards,csv},'/api/studio/reopen')
   if(r.status!=='QUOTED'||r.report.sha256!==sha||r.report.boards!==boards)throw Error('STALE')
   set(r)
  }catch(e){const k=e instanceof Error?e.message:'';warn(errors[k]||'未能核价，请核对工程、UTF-8 模板与字段。'+k)}
  finally{wait(false)}
 }
 return <section className="b30-panel p69">
 <div className="b30-bar"><b>品牌与替代料 · {boards} 套</b>
 <button disabled={busy} className="cp-primary" onClick={()=>load()}>{d?'重新加载公开参考价':'核对品牌与用料'}</button>
 {busy&&<span role="status">正在核对工程与阶梯价…</span>}</div>
 <div className="p78">
  <label className="b30-file">对照上次核价报告<input type="file" accept=".json" aria-label="对照上次核价报告" disabled={busy} onChange={e=>{
   const file=e.target.files?.[0];e.target.value='';if(file)return compare(file)
  }}/></label>
  <small>工程 {sha.slice(0,12)} · 选取公开参考价 JSON。通过后用本次复算结果替换当前显示，恢复报告所选方案。</small>
 </div>
 {matched&&d&&<p role="status" className="p78-pass">复算一致 · 工程、{boards} 套、价格快照及 {d.options.length} 个方案均匹配。{o?.id===matched?'当前为报告所选方案。':'当前已切换方案。'}仅核对数据一致性，未验证实际报价。</p>}
 {error&&<p role="alert">{error}</p>}
 {res&&d&&o&&book?<><div className="p69-note">
 <b>{book.mode==='REFERENCE'?'公开参考 · USD · 2026-12-28 查阅，缓存日期不同，税费未知':(book.mode==='DEMO'?'模拟测试，禁止采购':'自报含税，凭证未验')+' · CNY · '+book.date+' · '+book.vendor+' · '+book.terms}</b>
 <p>仅计算元件，未含制板、贴装及运费。整板报价未齐，差额不能作为实际节省。品牌按发源地归类，生产地均未核实。</p></div>
 <div className="p69-grid">{d.options.map((v,i)=>
 <button key={v.id} disabled={busy} aria-pressed={selected===i} onClick={()=>pick(i)}>
 <span>{i===0?'原方案':Object.values(v.changes).map(k=>d.parts[k].label+' '+k).join(' + ')}</span>
 <strong>{v.amount==null?'未齐':money(v.amount)+' '+book.currency}</strong>
 <span>大陆品牌 {v.mainland}/{d.count} 位号 {i!==0&&v.delta!=null?' · 差额 '+(v.delta>0?'+':'')+money(v.delta):''}</span>
 {v.id===d.lowest&&<em>齐价方案中最低</em>}{v.id===d.mainlandLowest&&<em>全大陆品牌中最低</em>}</button>)}</div>
 {selected!==0&&<div className="a60-warn"><b>候选清单，未写回原理图或 PCB，需单独验证。</b>
 {o.changes.C23162&&<p>R1、R2 同换 · 0603 / 4.7 kΩ / ±1% / 100 mW / 75 V。复核温漂、降额曲线与焊盘。</p>}
 {o.changes.C2846678&&<p>C1 · 0603 / 100 nF / X7R / ±10% / 16 V。复核直流偏压下的有效容量、器件高度和温度特性。</p>}</div>}
 <div className="rv-scroll"><table><thead><tr>{['位号','料号 / 型号','品牌来源','需求 → 订购','起订 / 倍数','库存快照','阶梯 / 单价','小计','价格来源'].map(v=><th key={v}>{v}</th>)}</tr></thead>
 <tbody>{Object.entries(o.lines).map(([k,line])=>{
  const part=d.parts[k],p=book.offers[k]
  return <tr key={k}><th>{line.refs.join(' ')}</th>
  <td><a href={part.specURL} target="_blank" rel="noreferrer">{k}</a><br/>{part.model}</td>
  <td><a href={part.brandSource} target="_blank" rel="noreferrer">{part.label}</a> · {part.region==='MAINLAND'?'大陆':'台湾'}</td>
  <td>{line.need} → {line.orderQty??'—'}</td><td>{p?p.moq+' / '+p.multiple:'—'}</td>
  <td>{p?.stockSnapshot??'—'}</td><td>{line.threshold??'—'} / {money(line.unit)}</td>
  <td>{line.reason==='STOCK_SHORT'?'库存不足':line.reason?'缺价':money(line.subtotal)}</td>
  <td>{p?.url?<a href={p.url} target="_blank" rel="noreferrer">缓存 {p.cacheAge}</a>:p?'CSV':'—'}</td></tr>
 })}</tbody></table></div>
 <div className="b30-bar">
 <button onClick={()=>output('_review.csv',reviewCSV(o,d))}>导出复核 BOM</button>
 <button onClick={()=>output('_report.json',JSON.stringify({selected:o.id,report:d},null,2))}>导出核价报告</button>
 <button onClick={()=>output('_template.csv','\ufeff'+res.template)}>下载报价模板</button></div>
 </>:<p>按位号统计品牌，合并料号计算起订量、阶梯价与库存。可改用自己的含税报价。更改套数后需重新导入。</p>}
 <details><summary>导入同条件报价 CSV</summary>
 <p>填写同一供应商、同日、同条款、CNY、含税 true，单价以万分元为单位。凭证填小写 SHA-256。无报价可删除对应行，缺项不会补用公开价。报告包含所填信息，请勿上传隐私数据。</p>
 <input type="file" accept=".csv" aria-label="导入报价" disabled={busy} onChange={e=>{
 const f=e.target.files?.[0];e.target.value='';if(f)return load(f)
 }}/></details>
 </section>
}
