import {useState} from 'react'
type Save=(s:string,b:Blob)=>void
type Line={code:string,url:string,mpn:string,refs:string[],buy:number,spares?:number,extra?:number,required:number,unit:string,fen:number,stock:number,proof:string}
type Report={chargeBreakdown?:{tier:string,terms:Record<string,string>,feesFen:Record<string,number>}[],reviewHash:string,status:string,verifiedSavings:number|null,missing:string[],reconciliation:Record<string,number[]>|null,
 options:{tier:string,documents?:string,quoteId?:string,process?:string,destination?:string,days?:number,date?:string,validTo?:string,lines:Line[],fees:Record<string,number>,totalFen:number|null}[]}
const money=(n?:number|null)=>n==null?'待核':('¥'+(n/100).toFixed(2))
export async function encoded(file:File,max=12000000){
 if(!file.size||file.size>max)throw Error('文件为空或超过 '+max/1000000+' MB')
 const data=new Uint8Array(await file.arrayBuffer())
 let s=''
 for(let i=0;i<data.length;i+=8192)s+=String.fromCharCode(...data.subarray(i,i+8192))
 return btoa(s)
}
export async function rpc(body:object){
 const response=await fetch('/api/intake',{method:'POST',headers:{'Content-Type':'application/json','X-CostPilot':'s9'},body:JSON.stringify(body)})
 if(!response.ok)throw Error('请求过大或本地服务不可用。')
 const data=await response.json()
 if(data.status!=='OK'||data.release!==false)throw Error(data.reason||'本机检查未完成。')
 return data
}
export function Stock(props:{input:object,save:Save}){
 // New board, quantity or edits invalidate the entire file and operator state.
 return <QuoteSession key={JSON.stringify(props.input)} {...props}/>
}
function QuoteSession({input,save}:{input:object,save:Save}){
 const [q,Q]=useState<Report>(),[file,F]=useState<File>(),[err,E]=useState(''),[busy,B]=useState(false)
 const [name,N]=useState(''),[ok,O]=useState(false)
 const download=(s:string,data:object)=>save(s,new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
 async function run(kind:string){
   B(true);E('');if(kind==='check'){O(false);N('');Q(undefined)}
   try{
    if(kind==='form'){
      const r=await rpc(input)
      if(!r.form)throw Error('未找到展开的板上物料。')
      download('quotes.json',r.form)
    }else if(file){
      const proof=await encoded(file)
      const r=await rpc({...input,proof,...(kind==='sign'?{confirmed:ok,reviewer:name,reviewHash:q?.reviewHash}:{})})
      if(!r.quote)throw Error('缺少复核结果。')
      Q(r.quote)
    }
   }catch(e){Q(undefined);E((e as Error).message)}finally{B(false)}
 }
 return <section className="dl"><h3>同板三档现货核价</h3>
  <p>以本次板上位号和批量为准，比较低成本、均衡、高可靠性优先三套兼容选料。外接模组、不同电路架构不在此金额内。此页读取商城和贴装报价凭证，未连接实时账户。</p>
  <div className="sc-actions"><button onClick={()=>run('form')} disabled={busy}>下载逐位号询价表</button>
   <a href="https://www.szlcsc.com/lc_agent.html" target="_blank" rel="noreferrer">立创商城查价 ↗</a>
   <label>导入报价原件 ZIP<input aria-label="导入报价原件" type="file" accept=".zip" disabled={busy} onChange={e=>{F(e.target.files?.[0]);O(false);Q(undefined);N('');E('')}}/></label>
   <button className="cp-primary" disabled={!file||busy} onClick={()=>run('check')}>核对三档报价</button></div>
  <details><summary>凭证格式与计价口径</summary><p>按随包说明填写 quotes.json，每档的 items 都要逐位号核实料号和封装。mpn 只填厂家完整料号，不能填标称值或用途。未识别的型号请查原件后补入。原始商城报价、制板及贴装单和表格压在 ZIP 根目录，最大 12 MB。单价支持 6 位小数，同料合并需求后加备损件数 spares，再按起订量和包装倍数取阶梯。多份报价原件用 | 分隔，例如 pcb.pdf|smt.pdf。行金额四舍五入到分。100 块 RC 验收板三档费用原件须同时引用 charges.csv 和正式单据，明细随询价包提供。签收需人工逐张查看原件，软件不鉴定文件真伪。</p></details>
  {err&&<p role="alert" className="pl-error">{err}</p>}
  {!q&&<p>INCOMPLETE　尚无已核定降本金额</p>}
  {q&&<><h4>{q.status}　{q.verifiedSavings===null?'尚未核定降本':q.verifiedSavings===0?'人工复核 · 两档同价':(q.verifiedSavings>0?'人工复核 · 低成本档整批节省 ':'人工复核 · 低成本档整批多花 ')+money(Math.abs(q.verifiedSavings))}</h4>
    {q.missing.length>0&&<details open><summary>{q.missing.length} 项缺口</summary><div style={{maxHeight:170,overflow:'auto'}}>{q.missing.map(x=><p key={x}>{x}</p>)}</div></details>}
    {q.options.map(v=><details key={v.tier} open><summary>{v.tier}　整批试算 {money(v.totalFen)}　制板 {money(v.fees.pcb)}　贴装 {money(v.fees.assembly)}　运费 {money(v.fees.freight)}　其他 {money(v.fees.other)}</summary>
     {v.documents&&<p>单号 {v.quoteId} · {v.date} 至 {v.validTo} · {v.process} · {v.destination} · {v.days} 天 · 原件 {v.documents}</p>}
     <div className="pl-scroll"><table><thead><tr>{['位号','商城编号','型号','净需求 / 备损 / 起订包装余量 / 实购','现货','含税单价','行小计','原件'].map(x=><th key={x}>{x}</th>)}</tr></thead>
      <tbody>{v.lines.map(l=><tr key={l.code}><td>{l.refs.join(' ')}</td><td><a href={l.url} target="_blank" rel="noreferrer">{l.code}</a></td><td>{l.mpn}</td><td>{l.required} / {l.spares??0} / {l.extra??0} / {l.buy}</td><td>{l.stock}</td><td>{l.unit}</td><td>{money(l.fen)}</td><td>{l.proof}</td></tr>)}</tbody></table></div></details>)}
    {q.chargeBreakdown?.map(c=><details key={'fees'+c.tier}><summary>{c.tier} · 工艺与六项费用</summary>
      <p>{Object.entries(c.terms).map(([k,v])=>k+' '+v).join(' · ')}</p><p>{Object.entries(c.feesFen).map(([k,v])=>k+' '+money(v)).join(' · ')}</p></details>)}
    {q.reconciliation&&<details><summary>逐位号差价与费用分摊</summary><table><thead><tr><th>位号或费用</th><th>均衡减低成本</th><th>高可靠减低成本</th></tr></thead><tbody>{Object.entries(q.reconciliation).map(([r,d])=><tr key={r}><td>{r}</td><td>{money(d[0])}</td><td>{money(d[1])}</td></tr>)}</tbody></table></details>}
    {q.status==='PENDING_REVIEW'&&<div className="pl-actions"><input placeholder="复核人" value={name} onChange={e=>N(e.target.value)}/><label><input type="checkbox" checked={ok} onChange={e=>O(e.target.checked)}/>我已核对商城原件、兼容性、含税工艺和交期</label><button disabled={busy||!ok||!name.trim()} onClick={()=>run('sign')}>登记人工复核</button></div>}
    {q.status==='REVIEWED'&&<p>如需回传 RC 板核价，请把人工复核回执放入工作副本的 Signed 目录，再运行采购复核。自动复算不会批准采购。</p>}
    <button className="cp-outline" disabled={busy} onClick={()=>download(q.status==='REVIEWED'?'cost-review.json':'cost-draft.json',q)}>{q.status==='REVIEWED'?'下载人工复核回执':'下载对账草稿'}</button></>}
 </section>
}
