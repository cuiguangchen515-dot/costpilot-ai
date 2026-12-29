import {Board48} from './Board48'
import {useState} from 'react'
import './budget45.css'
import './board48.css'

type Report={
 text:string,beforeSHA256:string,finalSHA256:string,finalFile:string,boards:number,budget:number,
 before:number,edited:number,final:number,circuitDelta:number,sourcingDelta:number,headroom:number,
 decision:'READY'|'OVER_BUDGET'|'KEEP',mainland:number,counts:{parts:number,pins:number,nets:number},
 pinChanges:Record<string,[string|null,string|null]>,substitutions:{refs:string[],old:string,new:string}[],
 minResistorVoltage:number,eligible:number,nativeStatus:string,release:false
}
export type Proof45={report:Report,ticket:string}
type Props={
 p:{file:string,archive:string,sha256:string,spec:{lanes:string},proof45?:Proof45},
 api:(body:object,path?:string)=>Promise<any>,apply:(project:any,boards:number)=>void,
 save:(name:string,data:Blob)=>void,wait:(v:boolean)=>void,custom:boolean
}
const money=(v:number)=>(v/10000).toFixed(4)
const signed=(v:number)=>(v>0?'+':'')+money(v)
const errors:Record<string,string>={
 BUDGET_GAP:'原版或改版缺价、库存不足，或没有符合条件的组合。已停止比较。',
 BUDGET_TEXT:'请按示例填写通道变更、大陆品牌限制、套数及美元元件总预算。最多四位小数。',
 NO_CHANGE:'通道没有变化。若只需换料，请选择“保持电路”。',
 DUPLICATE_OR_RANGE:'通道重复或超出当前板的范围。',FAMILY:'至少保留一路低通或分压。',
 STALE:'工程或价格已变化，请重新预览。',UNSUPPORTED_TEXT:'无法识别通道功能，请按示例修改。',
 RECEIPT_MISMATCH:'回执与当前工程或核价明细不符，未通过核对。'
}

function Comparison({r}:{r:Report}){
 const pins=Object.entries(r.pinChanges)
 return <>
 <div className="budget-grid">{[
   ['原版',money(r.before),'原物料与原电路'],
   ['仅改电路',money(r.edited),'功能变更 '+signed(r.circuitDelta)],
   ['同电路选料',money(r.final),'换料差额 '+signed(r.sourcingDelta)]
 ].map(([name,value,detail])=><div key={name}><small>{name}</small><strong>{value}</strong><small>{detail}</small></div>)}</div>
 <p className={r.headroom<0?'budget-over':'budget-ok'}>{r.boards} 套 · 元件预算 {money(r.budget)} USD　{r.headroom<0?'超出 '+money(-r.headroom)+' USD，未生成新版本':'余量 '+money(r.headroom)+' USD'}{r.decision==='KEEP'?' · 保留当前工程':''}</p>
 <p>{r.finalFile} · {r.counts.parts} 件 / {r.counts.pins} 脚 / {r.counts.nets} 网　大陆品牌 {r.mainland}/{r.counts.parts} · 可比组合 {r.eligible} 组</p>
 {r.substitutions.map(x=><p key={x.old}>{x.refs.join('、')}　{x.old} → {x.new}</p>)}
 {pins.length>0&&<details><summary>查看 {pins.length} 处引脚网络变化</summary>
 <table><thead><tr><th>引脚</th><th>原版</th><th>改版</th></tr></thead><tbody>
 {pins.map(([pin,[a,b]])=><tr key={pin}><td>{pin}</td><td>{a??'新增'}</td><td>{b??'移除'}</td></tr>)}</tbody></table></details>}
 <p>电阻最低额定电压 {r.minResistorVoltage} V。品牌归属不代表产地。仅为元件参考价，整板核价不完整，改版需重新做原生 DRC。</p>
 </>
}

export function Budget45({p,api,apply,save,wait,custom}:Props){
 const edit=p.spec.lanes[0]==='T'?'把CH1改成一级低通':'把CH1改成两级低通'
 const sample=edit+'，限大陆品牌，100套元件预算不超过14美元'
 const [text,write]=useState(sample),[pending,preview]=useState<Proof45>(),[verified,match]=useState<Proof45>()
 const [err,error]=useState('')
 const current=verified||p.proof45
 const change=(v:string)=>{write(v);preview(undefined);error('')}
 async function request(confirm?:string){
  wait(true);error('')
  try{
   const out=await api({op:'budget45',archive:p.archive,text,...(confirm?{confirm}:{})},'/api/studio/reopen')
   const proof:Proof45=confirm?out.receipt:out
   const r=proof.report
   if(!proof.ticket||r.text!==text||r.beforeSHA256!==p.sha256||r.release!==false)throw Error('STALE')
   if(!confirm)preview(proof)
   else{
    if(proof.ticket!==confirm||pending?.report.finalSHA256!==r.finalSHA256||r.decision!=='READY'||
       out.project.sha256!==r.finalSHA256||r.headroom<0)throw Error('STALE')
    preview(undefined);apply({...out.project,proof45:proof},r.boards)
   }
  }catch(e){preview(undefined);error(errors[(e as Error).message]||'无法安全计算本次变更，工程已保留。')}
  finally{wait(false)}
 }
 async function verify(f:File){
  wait(true);error('');match(undefined);preview(undefined)
  try{
   if(f.size>64000)throw Error()
   const raw=await f.text()
   const out=await api({op:'budget45',archive:p.archive,receipt:JSON.parse(raw)},'/api/studio/reopen')
   if(out.status!=='MATCH'||out.sha256!==p.sha256||out.report.finalSHA256!==p.sha256)throw Error()
   match({report:out.report,ticket:JSON.parse(raw).ticket})
  }catch{error(errors.RECEIPT_MISMATCH)}finally{wait(false)}
 }
 return <section className="budget45" aria-label="预算改板">
 <div className="b30-bar"><strong>预算改板</strong><span>本地规则 · 大陆品牌 · LCSC 美元快照</span>
 <label className="b30-file">核对预算回执<input type="file" accept=".json" onChange={e=>{
 const f=e.target.files?.[0];e.target.value='';if(f)return verify(f)}}/></label>
 {current&&<button onClick={()=>save('S45_'+p.file+'_budget.json',new Blob([JSON.stringify(current,null,2)],{type:'application/json'}))}>导出预算回执</button>}</div>
 {current&&<div className="budget-receipt"><strong>{verified?'回执匹配 · 已复算当前工程':'已生成预算版本'}</strong>
 <p>{current.report.text}　{money(current.report.final)} USD</p>
 <code>SHA-256　{p.sha256}</code>
 {verified&&<p>核对当前文件字节及成本计算。原版按配置重建，未核对原版文件字节。</p>}
 <details><summary>查看本版成本与引脚变化</summary><Comparison r={current.report}/></details></div>}
 {custom?<p>已导入自定义报价。预算改板仅用美元快照，移除自定义报价后可预览。</p>:<>
 <p>按指令中的套数计算元件总价。确认后同步板数并保留旧版本。</p>
 <div className="b30-bar"><button onClick={()=>change(sample)}>改动 CH1</button>
 <button onClick={()=>change('保持电路，限大陆品牌，100套元件预算不超过14美元')}>保持电路</button></div>
 <textarea aria-label="预算改板指令" maxLength={240} rows={2} value={text} onChange={e=>change(e.target.value)}/>
 <div className="b30-bar"><button disabled={!text.trim()} onClick={()=>request()}>预览预算方案</button>
 {pending&&<button onClick={()=>preview(undefined)}>收起预览</button>}</div>
 {pending&&<><Comparison r={pending.report}/>
 {pending.report.decision==='READY'&&<button className="cp-primary" onClick={()=>request(pending.ticket)}>确认改板并重新核价</button>}</>}
 </>}
 {err&&<p role="alert">{err}</p>}
 <Board48 key={p.sha256+(current?.ticket||'')} p={p} proof={current} api={api} wait={wait} save={save}/>
 </section>
}
