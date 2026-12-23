import parts from './parts14.json'
import {useState} from 'react'
import type {Revision,Preview} from './Editor'
import './desk15.css'

export type Decision={
 version:number,sha256:string,count:number,demo:boolean,reason:string,realQuote:string,
 tiers:{tier:string,note:string,block:string[],width:number,height:number,totalCNY:string|null,unboundRefs:string[]}[],
 candidate?:{original:Line,alternative:Line,lineDelta:string|null,command:string,metric:{value:number},unchangedLines:number}}
type Line={mpn:string,supplier:string,amountCNY:string|null,buy:number|null}
type Message={text:string,answer:string}
export type Journal=Message[]
export function EditThread({events,preview,disabled,confirm,cancel,target}:{events:Journal,preview?:Preview,disabled:boolean,
 confirm:()=>void,cancel:()=>void,target?:number}){
 const p=preview?.plan
 return <>{events.map(({text,answer},i)=><div className="cp-turn" key={i}>
 <div className="cp-user">{text}</div><section><b>工程助手 · 本地</b><p>{answer}</p></section></div>)}
 {p&&<section className="d15-plan" aria-label="待确认修改">
 <strong>{p.steps?.length||1} 项变更 · 确认后写入新版本</strong>
 {p.frequencyGoal&&<p className="cp-reopen"><b>{p.frequencyGoal.channels.join('、')} · 目标 {p.frequencyGoal.hz} Hz</b><br/>
   标称计算 {p.frequencyGoal.idealHz} Hz · 偏差 {p.frequencyGoal.errorPct}% · 允许 {p.frequencyGoal.tolerancePct}%<br/>
   未计器件容差、采样负载或直流偏压。</p>}
 {(p.steps||[p]).map(s=><div className="d15-line" key={s.ref}>
 <b>{s.channel&&s.channel+' / '}{s.ref}　{s.old.Nominal} → {s.new.Nominal}</b>
 <div>{s.old.Value} → {s.new.Value}</div><small>{s.old.Supplier} → {s.new.Supplier}</small>
 {s.channel&&<p>单路理想截止频率 {s.before.value} → {s.after.value} Hz</p>}</div>)}
 {!p.channel&&<p>{p.before.label}　{p.before.value} → {p.after.value} {p.after.unit}</p>}
 {!!target&&<p className="cp-warn">目标 {target} Hz，修改后相对偏差 {((p.after.value/target-1)*100).toFixed(2)}%。尚未验证电气等效。</p>}
 <p>影响网络 {p.impact.nets.join('、')}。核对 {p.impact.tracks.length} 段走线、{p.impact.vias.length} 个过孔，铜层几何保持不变。</p>
 {(p.steps||[p]).some(s=>s.new.Supplier==='C2170129')&&<p className="cp-warn">C2170129 仅供评审。原焊盘 0.90 × 0.95 mm，候选 B 级推荐 0.95 × 1.00 mm，须复核适配及有效容值。</p>}
 {p.channel&&<p className="cp-warn">只按 1 kΩ 一阶 RC 估算，采样建立时间、偏压、封装及供货待核。未覆盖三档报价。</p>}
 <div className="cp-rail"><button disabled={disabled} onClick={cancel}>取消</button>
 <button className="cp-primary" disabled={disabled} onClick={confirm}>确认应用修改</button></div></section>}</>
}

export function Versions({rev,disabled,send}:{rev:Revision,disabled:boolean,send:(op:string,d:object)=>void}){
 return <section className="d15-versions"><div className="cp-rail"><strong>会话版本 · V{rev.version}</strong>
 <button disabled={disabled||!rev.history.length} onClick={()=>send('undo',{version:rev.version})}>撤销上一步</button></div>
 <details><summary>查看和恢复版本（{rev.timeline.length}）</summary>
 <p>恢复会新增一个版本，原记录保留。刷新或新对话后需重新生成。</p>
 {rev.timeline.slice().reverse().map(x=><div className="d15-line" key={x.index}>
 <b>V{x.index}　{x.command}</b><div className="cp-rail"><small>{x.sha256.slice(0,12)}</small>
 {rev.sha256===x.sha256?<small>与当前相同</small>:<button disabled={disabled} onClick={()=>send('restore',
 {version:rev.version,sha256:rev.sha256,index:x.index,target:x.sha256})}>恢复 V{x.index}</button>}</div></div>)}</details>
 </section>
}
const names:Record<string,string>={direct:'精简',standard:'均衡',guard:'增强'}
export function CostDecision({result:r,tier,select,fill,disabled}:{result:Decision,tier:string,select:(s:string)=>void,fill:(s:string)=>void,disabled:boolean}){
 const row=r.tiers.find(v=>v.tier===tier),x=r.candidate
 return <section className="d15-cost"><b>方案评审 · {r.count} 套 · {r.demo?'模拟单价':'本地价格表'}</b>
 <div className="d15-tabs">{r.tiers.map(t=><button key={t.tier} aria-pressed={tier===t.tier}
 disabled={disabled} onClick={()=>select(t.tier)}>{names[t.tier]}</button>)}</div>
 {row&&<><p>{row.width} × {row.height} mm · {row.totalCNY===null?'缺价':'¥ '+row.totalCNY}</p>
 <p>{row.note}</p>{row.block.map(b=><div className="cp-warn" key={b}>{b}</div>)}
 <small>选择仅用于评审和导出。精简和增强不改写当前均衡版工程。</small></>}
 {x&&tier==='standard'&&<div className="d15-line"><b>C1 同标称换型 · 相对当前版本</b>
 {[x.original,x.alternative].map((a,i)=><div className="d15-line" key={a.supplier}>{i?'候选':'当前'}　{a.mpn}<br/>
 {a.supplier} · {a.amountCNY===null?'缺价':a.buy+' 件 / ¥ '+a.amountCNY}</div>)}
 <p>C1 物料差额（候选减当前） {x.lineDelta===null?'未知':'¥ '+x.lineDelta}。其余 {x.unchangedLines} 行一致，理想频率 {x.metric.value} Hz。</p>
 <button className="cp-outline cp-wide" disabled={disabled} onClick={()=>fill(x.command)}>填入换型指令</button></div>}
 <p className="cp-warn">{r.reason} 整板同条件节省额未知。不可据此下单。</p></section>
}

export function searchParts(query:string, onlyRecorded:boolean){
 const term=query.trim().toLowerCase()
 return parts.filter(p=>{
  const unbound=p.code==='UNBOUND'
  if(onlyRecorded&&unbound)return false
  return [p.model,p.nominal,p.code,p.footprint,p.source,...Object.keys(p.uses),
   unbound?'待绑定 未绑定':''].join(' ').toLowerCase().includes(term)
 })
}

export function PartsLibrary(){
 const [query,search]=useState('')
 const [only,filter]=useState(false)
 const hits=searchParts(query,only)
 return <details className="d15-parts"><summary>器件库 · {parts.length} 条模板及候选记录</summary>
 <p>记录按型号、物料编号、标称值和封装区分。同名未绑定项不会自动套用其他模板的编号。</p>
 <input type="search" aria-label="搜索器件" placeholder="型号、料号、封装、模板或未绑定" value={query} onChange={e=>search(e.target.value)}/>
 <label><input type="checkbox" checked={only} onChange={e=>filter(e.target.checked)}/> 仅看已记录料号</label>
 <p>{hits.length} 条结果 · 仅供查阅，非库存或适配凭证</p>
 {only&&!hits.length&&searchParts(query,false).length>0&&<p>取消“仅看已记录料号”可查看未绑定项。</p>}
 {hits.map(p=><div key={[p.model,p.code,p.footprint,p.source,p.nominal].join('|')} className="d15-line">
 <b>{p.model}　{p.source}</b><p>{p.code==='UNBOUND'?'待绑定':p.code} · {p.footprint}</p>
 <small>{Object.entries(p.uses).map(([profile,refs])=>profile+' '+refs.join('、')).join(' / ')}</small>
 </div>)}</details>
}
