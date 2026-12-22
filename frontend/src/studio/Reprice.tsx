type Component = {Supplier:string, Nominal:string, Value:string}
type Line = {refs:string[],supplier:string,mpn:string,required:number,buy:number|null,channel:string,amountCNY:string|null}
type Metric = {label:string,value:number,unit:string}
export type Repriced = {
  editQuote:{targetHz?:number,offsetPercent?:number,version:number,sha256:string,baseSha256:string,
    changes:{ref:string,old:Component,next:Component}[],originalMetric:Metric,currentMetric:Metric}
  demo:boolean, count:number, priceSource:string, priceAsOf:string
  rows:{unboundRefs?:string[],tier:string,width:number,height:number,previousCNY:string|null,totalCNY:string|null,
    deltaCNY:string|null,lines:Line[],beforeLines:Line[],block:string[],sameBoard:{aCNY:string|null,bCNY:string|null,differenceCNY:string|null}}[]
}
const names:Record<string,string>={direct:'精简',standard:'均衡',guard:'增强'}
const amount=(v:string|null)=>v===null?'—':v
const signed=(v:string|null)=>v===null?'—':(Number(v)>0?'+':'')+v

export function Reprice({value:q}:{value:Repriced}){
  const {version,changes,originalMetric:before,currentMetric:after}=q.editQuote
  const standard=q.rows.find(r=>r.tier==='standard')
  const channel=standard?.sameBoard
  return <section className="cp-reprice" aria-label="改件核价" aria-live="polite">
    <div className="rp-heading"><strong>原始工程 → 版本 {version}</strong><span>{q.count} 套 · 元</span></div>
    {q.demo&&<p className="rp-demo">模拟单价 · 仅用于演示</p>}
    <div className="rp-metric">{before.label}<strong>{before.value} → {after.value} {after.unit}</strong></div>
    {q.editQuote.targetHz!==undefined&&<p className="rp-demo">需求 {q.editQuote.targetHz} Hz · 当前偏差 {q.editQuote.offsetPercent}%。未验证功能等效。</p>}
    {changes.some(c=>c.next.Supplier==='C2170129')&&<p className="rp-demo">C1 仅供换型评审。{q.demo?'同标称模拟价设为相同，不代表实际差价。':'尚无经核实的含税同日报价。'}</p>}
    {standard?.unboundRefs?.length ? <p className="rp-demo">均衡版待绑定料号 · {standard.unboundRefs.join('、')}。{q.demo?'模拟金额含占位单价。':'材料总额与渠道差额暂缺。'}</p>:null}
    {changes.length===0?<p>物料已恢复至初始配置。</p>:changes.map(c=>
      <div className="rp-change" key={c.ref}><b>{c.ref}</b>
        <span>{c.old.Nominal} → {c.next.Nominal}<small>{c.old.Supplier} → {c.next.Supplier}</small></span></div>)}
    <table><thead><tr><th>方案</th><th>原始</th><th>当前</th><th>差额</th></tr></thead>
      <tbody>{q.rows.map(r=><tr key={r.tier}><th>{names[r.tier]}</th>
        <td>{amount(r.previousCNY)}</td><td>{amount(r.totalCNY)}</td><td>{signed(r.deltaCNY)}</td></tr>)}</tbody></table>
    <small>同一档位按同一价格表重算。仅均衡版对应当前工程，改值可能改变性能。</small>
    {channel&&<div className="rp-metric">当前均衡版 · 同一份 BOM
      <strong>A {amount(channel.aCNY)}　B {amount(channel.bCNY)}</strong>
      <small>全选 B 与全选 A 的差额 {signed(channel.differenceCNY)} 元。含已填起订量、包装和附加费。任一渠道缺价时不比较。</small>
    </div>}
    {q.rows.some(r=>r.deltaCNY===null)&&<p className="rp-demo">缺价金额留空。展开明细可查缺失的料号。</p>}
    {q.rows.map(r=><details key={r.tier}><summary>{names[r.tier]}明细 · {r.width} × {r.height} mm</summary>
      {r.beforeLines.filter(l=>l.amountCNY===null).map(l=><p key={l.supplier}>原始缺价 · {l.refs.join('、')} {l.supplier}</p>)}
      {r.lines.map(l=><div key={l.supplier} className="rp-line"><b>{l.refs.join('、')} · {l.mpn}</b>
        <div>{l.supplier} · 需 {l.required} 件</div>
        {l.amountCNY===null?<strong>当前缺价</strong>:<div>取 {l.channel} · 计价 {l.buy} 件 · ¥ {l.amountCNY}</div>}</div>)}
      {r.block.length>0&&<p>{r.block.join(' · ')}</p>}</details>)}
    <small>来源 {q.priceSource==='NONE'?'未提供':q.priceSource} · {q.priceAsOf==='UNKNOWN'?'日期未知':q.priceAsOf}。时效未核验，未含制板、装配和运费，不可据此下单。</small>
  </section>
}