import './review36.css'

type Round={time:string,checks:number,issues:number,airwires:number|null,sha256:string}
type Site={ref:string,signal:string,returnNet:string,match:boolean,dimensions:null|{
 pitch:number,longSide:number,shortSide:number,transverseSpan:number}}
export type Review={
 native:{status:string,reason?:string,exactDownload?:boolean,evidence?:{
   supplement?:{airwires:number,nets:number,createdCN:string},date:string,eda:string,folder:string,rounds:Round[],schematicIssues:number,afterSHA256:string}}
 connectors:{binding?:string,code?:string,sites:Site[],compatibleDimensions:boolean,drawing:string,mpn:string}
 quoteTemplate:object
}
export type Option36={family:string,decision:string,refs:string[],text:string|null,fromCode:string,toCode:string,
 nativeStatus:string,referenceDelta:number|null,alternative:{pricedSubtotal:number|null}}

export function Native36({p,download}:{p:Review,download:()=>void}){
 const n=p.native,e=n.status==='ARCHIVED_MATCH'?n.evidence:undefined,c=p.connectors
 return <div className="rv36">
  {e?<details className="rv-pass">
    <summary>原生 DRC · 历史双轮通过 <span>{e.date}　每轮 {e.rounds[0].checks} 项 · 0 问题{e.supplement?' · 后续补证 0 飞线':' · 0 飞线'}</span></summary>
    <p>当前工程内容与归档样例一致。{n.exactDownload?'下载文件逐字节一致。':'两个工程文件内容一致，压缩包字节不同。'}本次未运行嘉立创。</p>
    <p>嘉立创专业版 {e.eda}　原理图 {e.schematicIssues} 问题　归档目录 {e.folder}</p>
    {e.rounds.map((r,i)=><div key={r.time}><b>{i?'关标签重开后':'双面重铺后'}　{r.time}</b>
     <p>{r.checks} 项 · {r.issues} 问题 · {r.airwires===null?'飞线未记录':r.airwires+' 飞线'}</p><code>PDF SHA-256　{r.sha256}</code></div>)}
    {e.supplement&&<p>后续补证 · {e.supplement.nets} 网 · {e.supplement.airwires} 飞线　PDF 创建于 {e.supplement.createdCN}</p>}
    <p>回存件 SHA-256</p><code>{e.afterSHA256}</code>
   </details>:<div className="rv-pending"><b>原生 DRC 待验</b>
    <span>{n.reason==='NO_RECEIPT'?'当前设计暂无匹配报告。':'验收记录不可用或内容不匹配。'}请在嘉立创中复核。</span></div>}
  <details>
    <summary>{c.code?<span>接插件核对 · {c.sites.length} 个已选型 · 机械配合待核实</span>:<>接插件核对 · {c.sites.length} 个未绑定 <span>{c.compatibleDimensions?'焊盘尺寸吻合':'尺寸待复核'} · 引脚顺序和机械配合待确认</span></>}</summary>
    {!c.code&&<p>图纸候选 <a href={c.drawing} rel="noreferrer" target="_blank">Harwin {c.mpn} ↗</a>。尺寸相同不能证明可替换，工程内料号保持 UNBOUND。</p>}
    <div className="rv-scroll"><table><thead><tr><th>位号</th><th>1 脚 / 2 脚</th><th>间距 mm</th><th>焊盘 mm</th><th>跨度 mm</th><th>尺寸</th></tr></thead>
    <tbody>{c.sites.map(s=><tr key={s.ref}><td>{s.ref}</td><td>{s.signal} / {s.returnNet}</td>
     <td>{s.dimensions?.pitch}</td><td>{s.dimensions&&s.dimensions.longSide+' × '+s.dimensions.shortSide}</td>
     <td>{s.dimensions?.transverseSpan}</td><td>{s.match?'吻合':'待核'}</td></tr>)}</tbody></table></div>
    <button onClick={download}>下载本工程报价模板</button>
    <p>仅接受同一日期、供应商和条款的人民币含税表。单价用万分之一元。{c.code?"接插件报价请填入 C5160785 行。":"没有接插件凭证时请删除 connector 整项，保留未绑定状态。"}填写资料只用于条件试算。</p>
  </details></div>
}

export function OptionPanel({option:o,currency,preview}:{option:Option36,currency:string,preview:(s:string)=>void}){
 const difference=o.referenceDelta
 return <div className="rv-option"><div className="b30-bar"><b>同电路换料比较</b>
  <span>{o.fromCode} → {o.toCode}</span><span>{o.refs.join(' · ')}</span></div>
  <p>{difference===null?'缺价或库存不足，暂停比较。':
    difference<0?'按当前板数和同一报价表，已计价物料可少 '+(-difference/10000).toFixed(4)+' '+currency+'，仅供参考。':
    difference===0?'两种方案小计相同，保留现版。':'替代方案多 '+(difference/10000).toFixed(4)+' '+currency+'，保留现版。'}</p>
  {o.text&&<div className="b30-bar"><button onClick={()=>preview(o.text!)}>预览换料</button>
    <small>仅调整 10 kΩ 电阻。{o.nativeStatus==='ARCHIVED_MATCH'?'目标设计有历史验收记录。':'目标设计需重新验证。'}确认后请重新核价。</small></div>}
 </div>
}
