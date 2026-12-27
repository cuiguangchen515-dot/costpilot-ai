import {useState} from 'react'
import './choice51.css'

type Props={p:{file:string,archive:string,sha256:string},api:(body:object,path?:string)=>Promise<any>,
 wait:(flag:boolean)=>void,save:(name:string,data:Blob)=>void}
type Cost={file:string,components:number|null,fees:Record<string,number|null>,total:number|null,missing:Record<string,string>}
type Plan={decision:'INCOMPLETE'|'OVER_BUDGET'|'KEEP'|'PREVIEW',current:Cost,alternative:Cost,boards:number,
 beforeSHA256:string,source:string,changes:{refs:string[],old:string,new:string}[],delta:number|null,cap:number,
 mainland:number,componentUSD:number,limitUSD:number,headroom:number|null,nativeStatus:string}
type Preview={report:Plan,ticket:string,addon:string}
type Output={project:Props['p'],receipt:{finalSHA256:string,ticket:string}}
const amount=(v:number|null)=>v===null?'缺项':(v/10000).toFixed(4)
const messages:Record<string,string>={
 NO_OPTION:'按原预算、品牌和电阻耐压筛选后，没有唯一可比备选。',BASE_GAP:'请先补全整板报价。',
 DIFFERENT_TERMS:'批次、来源、报价条件或基础记录不一致，请重新导出模板。',STALE:'预览已过期，请重新计算。',
 MATERIALS:'请核对备选料号、型号、单价、库存与凭证。',AMOUNT:'请按模板填写非负费用，未知填 null。',
 EVIDENCE:'请填写服务报价的凭证散列。',BASE_RECORD:'整板记录未通过重新核对。',DESIGN:'工程与方案校验未通过。'
}
const fees={pcb:'制板',assembly:'贴装',shipping:'物流',other:'其他'}
function Summary({r,matched=false}:{r:Plan,matched?:boolean}){
 const a=r.alternative,c=r.current
 const rows:[string,number|null,number|null][]=[['元件',c.components,a.components]]
 for(const [k,v] of Object.entries(fees))rows.push([v,c.fees[k],a.fees[k]])
 rows.push(['整板合计',c.total,a.total])
 return <>
 <div className="b48-caption"><b>{r.source==='DEMO'?'模拟数据':'用户报价 · 未核验'}</b>
 <span>{r.boards} 套 · 含税人民币 · 整批上限 {amount(r.cap)} 元</span></div>
 <div className="rv-scroll"><table><thead><tr><th>整批费用（元）</th><th>C · 当前版<small>{c.file}</small></th>
 <th>D · 备选版<small>{a.file}</small></th></tr></thead>
 <tbody>{rows.map(([name,v,w])=><tr key={name}><th>{name}</th><td>{amount(v)}</td><td>{amount(w)}</td></tr>)}</tbody></table></div>
 {r.changes.map(x=><p key={x.refs.join()}><strong>{x.refs.join('、')}</strong>　{x.old} → {x.new}</p>)}
 <p>D 版 {r.mainland} 个器件均为大陆品牌 · 元件快照 {amount(r.componentUSD)} / {amount(r.limitUSD)} USD。品牌归属不代表生产地。</p>
 <div role="status" className={r.decision==='PREVIEW'?'b48-good':'b48-warn'}>
 {matched&&<strong>换料记录匹配 · 已按当前 D 版工程复算</strong>}
 {r.decision==='INCOMPLETE'?<><strong>INCOMPLETE · 暂停换料</strong>
 {Object.entries(a.missing).map(([key,why])=><p key={key}>{fees[key as keyof typeof fees]||key} · {why==='STOCK_SHORT'?'库存不足':why==='MISSING_FEE'?'未填费用':'缺少单价'}</p>)}</>:
 r.decision==='OVER_BUDGET'?<strong>两版都超出整批上限，暂停换料</strong>:
 r.decision==='KEEP'?<strong>备选版未降低整板成本，保留 C 版</strong>:
 <p><strong>按本次输入，D 版比 C 版少 {amount(-(r.delta!))} 元</strong>　预算余量 {amount(r.headroom)} 元</p>}
 </div>
 <p>仅供设计比较。D 版须单独核对原理图、PCB 和原生 DRC。禁止据此采购。</p>
 </>
}

export function Choice51({p,api,wait,save,packet,demo}:Props & {packet:object,demo:boolean}){
 const [cap,setCap]=useState(demo?'170':''),[preview,show]=useState<Preview>(),[output,setOutput]=useState<Output>()
 const [error,warn]=useState('')
 const valid=/^(0|[1-9][0-9]{0,7})(\.[0-9]{1,4})?$/.test(cap)&&Number(cap)>0
 const write=(name:string,data:object)=>save(name,new Blob([JSON.stringify(data)],{type:'application/json'}))
 function reset(){show(undefined);setOutput(undefined);warn('')}
 async function run(action:'template'|'preview'|'confirm',source?:File|string){
  const ticket=preview?.ticket
  if(action!=='confirm')reset()
  wait(true)
  try{
   if(typeof source==='object'&&source.size>48000)throw Error('SIZE')
   const addon=typeof source==='object'?await source.text():source
   const res=await api({op:'choice51',action,archive:p.archive,raw:JSON.stringify(packet),
    ...(action==='template'?{}:{addon,cap}),...(action==='confirm'?{ticket}:{})},'/api/studio/reopen')
   if(action==='template'&&res.status==='TEMPLATE')write('S51_'+p.file+'_template.json',res.template)
   else if(action==='preview'&&res.status==='PREVIEW'&&res.report.beforeSHA256===p.sha256&&addon){
    show({report:res.report,ticket:res.ticket,addon})
   }else if(action==='confirm'&&res.status==='GENERATED'&&res.receipt.ticket===ticket&&
     res.project.sha256===res.receipt.finalSHA256)setOutput(res)
   else throw Error('STALE')
  }catch(e){reset();warn(messages[(e as Error).message]||'比价失败，请核对当前整板记录和备选 JSON（限 48 KB）。')}
  finally{wait(false)}
 }
 return <section className="choice51" aria-label="同功能换料">
 <h3>同功能换料 · 大陆品牌</h3>
 <p>保持电路和原美元元件预算。单独设置人民币整批上限，仅比较 C 版与合规备选。</p>
 <div className="b30-bar b48-edit">
 <label>整批上限（元） <input value={cap} inputMode="decimal" aria-label="整批上限" onChange={e=>{reset();setCap(e.target.value)}}/></label>
 {demo&&<button disabled={!valid} onClick={()=>run('preview','DEMO')}>试算备选方案</button>}
 <button onClick={()=>run('template')}>导出备选报价模板</button>
 <label className="b30-file">导入备选报价<input type="file" disabled={!valid} aria-label="导入备选报价" accept=".json"
 onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)return run('preview',f)}}/></label></div>
 {!valid&&<p>请输入大于零的整批上限，最多四位小数。</p>}
 {error&&<p role="alert">{error}</p>}
 {preview&&<Summary r={preview.report}/>}
 {preview?.report.decision==='PREVIEW'&&!output&&<button className="cp-primary"
 onClick={()=>run('confirm',preview.addon)}>确认生成 D 版副本</button>}
 {output&&<><p role="status">已生成 {output.project.file}，当前打开的 C 版保持不变。请分别保存两个文件。</p>
 <div className="b30-bar"><button onClick={()=>save(output.project.file,new Blob([Uint8Array.from(atob(output.project.archive),c=>c.charCodeAt(0))]))}>下载 D 版工程</button>
 <button onClick={()=>write('S51_'+output.project.file+'_choice.json',output.receipt)}>导出换料记录</button></div>
 <p>记录内含原工程、报价和预算回执。请先检查敏感信息，再决定是否分享。</p></>}
 </section>
}

export function Replay51({p,api,wait}:Omit<Props,'save'>){
 const [report,show]=useState<Plan>(),[failed,fail]=useState(false)
 async function check(file:File){
  wait(true);show(undefined);fail(false)
  try{
   if(file.size>440000)throw Error()
   const res=await api({op:'choice51',action:'replay',archive:p.archive,raw:await file.text()},'/api/studio/reopen')
   if(res.status!=='MATCH'||res.sha256!==p.sha256)throw Error()
   show(res.report)
  }catch{fail(true)}finally{wait(false)}
 }
 return <section className="choice51" aria-label="换料复核">
 <label className="b30-file">复核换料记录<input type="file" aria-label="复核换料记录" accept=".json"
 onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)return check(f)}}/></label>
 <small>　重开 D 版后，选择对应的 S51 换料记录。</small>
 {failed&&<p role="alert">换料记录复核失败，请核对 D 版工程与原记录。</p>}
 {report&&<Summary r={report} matched/>}
 </section>
}
