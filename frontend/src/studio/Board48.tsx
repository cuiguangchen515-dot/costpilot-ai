import {useState} from 'react'
import type {Proof45} from './Budget45'
import {Choice51,Replay51} from './Choice51'
import './board48.css'

const steps=['A','B','C'] as const
const fees=['pcb','assembly','shipping','other'] as const
type Step=typeof steps[number]
type Fee=typeof fees[number]
type Row={file:string,components:number|null,total:number|null,fees:Record<Fee,number|null>,missing:Record<string,string>}
type Packet={
 proof45:Proof45,ticket:string,
 quote:{mode:'DEMO'|'USER',batches:Record<Step,{amounts:Record<Fee,number|null>}>},
 report:{source:'DEMO'|'USER_UNVERIFIED',release:false,finalSHA256:string,boards:number,date:string,
 materialVendor:string,serviceVendor:string,terms:string,stages:Record<Step,Row>,
 delta:{function:number,sourcing:number,partsOnly:number,net:number,feeChanges:Record<Fee,number>}|null}
}
type Props={p:{archive:string,sha256:string,file:string},proof?:Proof45,api:(body:object,path?:string)=>Promise<any>,
 wait:(v:boolean)=>void,save:(name:string,data:Blob)=>void}
const names={A:'原版',B:'仅改功能',C:'改后换料'}
const labels={pcb:'制板',assembly:'贴装',shipping:'物流',other:'其他'}
const messages:Record<string,string>={
 BINDING:'工程、套数或预算回执不匹配。请重新导出当前版本的模板。',MIXED_TERMS:'请统一报价日期、服务商、人民币含税条件与条款。',
 MATERIALS:'请核对料号、型号、单价阶梯、库存、日期和凭证散列。',AMOUNT:'费用应为非负整数，单位为万分之一元。缺项请填 null。',
 EVIDENCE:'请填写各版服务报价的 SHA-256。',RECEIPT_MISMATCH:'预算回执未通过当前工程复核。',
 REPLAY_MISMATCH:'报价或结果有改动，复算未通过。',MODE:'模拟报价不能直接改成用户报价。'
}
const money=(n:number|null)=>n===null?'缺项':(n/10000).toFixed(4)
const delta=(n:number)=>n>0?'增加 '+money(n):n<0?'减少 '+money(-n):'不变'

function Summary({packet,matched}:{packet:Packet,matched:boolean}){
 const r=packet.report,d=r.delta
 return <>
 <div className="b48-caption"><b>{r.source==='DEMO'?'模拟数据 · 不作实际报价':'用户报价 · 凭证未核实'}</b>
 <span>{r.date} · {r.boards} 套 · 人民币含税 · 整批金额（元）</span></div>
 {matched&&<p className="b48-good" role="status">整板记录匹配 · 当前工程与报价已复算</p>}
 <p>物料商 {r.materialVendor}　服务商 {r.serviceVendor}　条款 {r.terms}</p>
 <div className="rv-scroll"><table><thead><tr><th>成本项</th>{steps.map(k=><th key={k}>{names[k]}<small>{r.stages[k].file}</small></th>)}</tr></thead>
 <tbody>{(['components',...fees,'total'] as const).map(field=><tr key={field}>
 <th>{field==='components'?'元件':field==='total'?'整板合计':labels[field]}</th>
 {steps.map(k=>{const row=r.stages[k];return <td key={k}>{money(field==='components'||field==='total'?row[field]:row.fees[field])}</td>})}</tr>)}</tbody></table></div>
 {d?<div className={d.sourcing>0?'b48-warn':'b48-good'}>
 <strong>同功能换料后，整批成本{delta(d.sourcing)}{d.sourcing!==0?' 元':''}</strong>
 <p>元件{delta(d.partsOnly)}　{fees.filter(k=>d.feeChanges[k]!==0).map(k=>labels[k]+delta(d.feeChanges[k])).join('　')}</p>
 <p>仅改功能{delta(d.function)}　最终相对原版{delta(d.net)}（元）</p></div>:
 <div className="b48-warn"><strong>INCOMPLETE · 缺项时暂停整板比较</strong>
 {steps.map(k=>Object.entries(r.stages[k].missing).map(([code,why])=><p key={k+code}>
 {names[k]} · {labels[code as Fee]||code} · {why==='STOCK_SHORT'?'库存不足':why==='MISSING_FEE'?'未填费用':'缺少单价'}</p>))}</div>}
 </>
}

export function Board48({p,proof,api,wait,save}:Props){
 const [packet,show]=useState<Packet>(),[matched,match]=useState(false),[err,error]=useState('')
 const [fee,edit]=useState(''),[dirty,modify]=useState(false)
 const write=(suffix:string,v:object)=>save('S48_'+p.file+'_'+suffix+'.json',new Blob([JSON.stringify(v,null,2)],{type:'application/json'}))
 function reset(){show(undefined);match(false);error('');modify(false);edit('')}
 async function request(action:'template'|'calculate'|'demo'|'replay',src?:File|string){
  reset();wait(true)
  try{
   if(src&&typeof src!=='string'&&src.size>(action==='replay'?160000:48000))throw Error('QUOTE_FORMAT')
   const raw=typeof src==='string'?src:await src?.text()
   const response=await api({op:'board48',action,archive:p.archive,...(action==='replay'?{}:{proof45:proof}),...(raw!==undefined?{raw}:{})},'/api/studio/reopen')
   if(action==='template'){
    if(response.template?.finalSHA256!==p.sha256)throw Error('BINDING')
    write('template',response.template);return
   }
   const obj:Packet=response.packet
   if(obj.report.finalSHA256!==p.sha256||obj.report.release!==false||
      response.status!==(action==='replay'?'MATCH':'PRICED'))throw Error('REPLAY_MISMATCH')
   show(obj);match(action==='replay')
   const v=obj.report.stages.C.fees.assembly
   edit(v===null?'':money(v))
  }catch(e){error(messages[(e as Error).message]||'报价格式或文件大小不符合要求。请核对 JSON 模板。')}
  finally{wait(false)}
 }
 function load(action:'calculate'|'replay'){
  return <label className="b30-file">{action==='calculate'?'导入整板报价':'复核整板记录'}<input aria-label={action==='calculate'?'导入整板报价':'复核整板记录'}
   type="file" accept=".json" onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)return request(action,f)}}/></label>
 }
 const valid=fee===''||/^(0|[1-9][0-9]{0,7})(\.[0-9]{1,4})?$/.test(fee)
 return <details className="b48"><summary>整板核价 · 元件、制板、贴装与物流</summary>
 <p>本栏按 S45 回执的套数独立计算，使用同日人民币含税报价。不会换算美元或沿用下方报价。</p>
 <div className="b30-bar">{proof&&<>
 <button onClick={()=>request('demo')}>试算模拟报价</button>
 <button onClick={()=>request('template')}>导出整板报价模板</button>{load('calculate')}</>}{load('replay')}
 {(packet||err)&&<button onClick={reset}>清除试算</button>}</div>
 {!proof&&!packet&&<p>先在上方核对预算回执，或生成预算版本。已有整板记录可直接复核。</p>}
 {err&&<p role="alert">{err}</p>}
 {packet?.report.source==='DEMO'&&proof&&<div className="b30-bar b48-edit">
 <label>模拟 · 换料版整批贴装费（元） <input aria-label="模拟贴装费" inputMode="decimal" value={fee} onChange={e=>{edit(e.target.value);modify(true);match(false)}}/></label>
 <button disabled={!valid} onClick={()=>{
  const q=JSON.parse(JSON.stringify(packet.quote))
  q.batches.C.amounts.assembly=fee===''?null:Math.round(Number(fee)*10000)
  return request('calculate',JSON.stringify(q))
 }}>重算模拟费用</button><small>{!valid?'请输入非负金额，最多四位小数':dirty?'费用已变，请重算':'留空试验缺项'}</small></div>}
 {packet&&!dirty&&<><Summary packet={packet} matched={matched}/>
 <button onClick={()=>write('record',packet)}>导出整板记录</button>
 <p>记录含报价、条款、预算回执及散列，分享前请核对敏感信息。未独立核验凭证，禁止据此采购。</p>
 {packet.report.delta&&<Choice51 key={packet.ticket} p={p} api={api} save={save} wait={wait} packet={packet} demo={packet.report.source==='DEMO'}/>}</>}
 {!packet&&<Replay51 p={p} api={api} wait={wait}/>}
 </details>
}
