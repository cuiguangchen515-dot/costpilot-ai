import './materials.css'
type Item={ref:string,nominal:string,model:string,footprint:string,supplier:string,binding:string,channel:string}
type Observation={ref:string,mpn:string,date:string,minimum:number,multiple:number,stock:number,tiers:[number,string][]}
export type Readback={rows:Item[],unbound:string[],reference?:{case:string}|null,
  connectors:{ref:string,mpn:string,drawing:string,fit:{dimensionMatch:boolean}}[],observation?:Observation}
function saveBom(rows:Item[],file:string,digest:string){
  function cell(x:string){return '"'+(/^[=+@\-\t\r]/.test(x)?"'":"")+x.replace(/"/g,'""')+'"'}
  const data=[['位号','单板数量','标称','工程型号或描述','封装','工程料号','状态','通道','工程 SHA256'],
    ...rows.map(r=>[r.ref,'1',r.nominal,r.model,r.footprint,r.supplier,r.supplier?'工程记录，待核实':'未绑定',r.channel,digest])]
  const url=URL.createObjectURL(new Blob(['\ufeff'+data.map(row=>row.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}))
  const a=document.createElement('a');a.download=file.replace(/\.epro2$/, '')+'_BOM.csv';a.href=url;a.click()
  setTimeout(()=>URL.revokeObjectURL(url),30000)
}
export function lots(o:Observation,n:number){
  if(!Number.isInteger(n)||n<1||n>9999)return []
  const round=(k:number)=>Math.ceil(Math.max(k,o.minimum)/o.multiple)*o.multiple
  const choices=[...new Set([round(n),...o.tiers.filter(([k])=>k>n).map(([k])=>round(k))])]
  return choices.filter(q=>q<=o.stock).map(q=>{
    const tier=[...o.tiers].reverse().find(([k])=>q>=k)
    return {q,cost:tier?q*Math.round(Number(tier[1])*10000):Infinity}
  }).filter(v=>Number.isFinite(v.cost))
}
export function Materials({data:d,count,file,digest}:{data:Readback,count:string,file:string,digest:string}){
  const o=d.observation, n=/^[1-9][0-9]{0,3}$/.test(count)?Number(count):0
  const prices=o?lots(o,n):[], first=prices[0], best=[...prices].sort((a,b)=>a.cost-b.cost)[0]
  const same=d.connectors.filter(x=>x.fit.dimensionMatch)
  const money=(x:number)=>(x/10000).toFixed(2)
  return <section className="cp-materials" aria-label="当前工程物料">
    <div className="cp-mhead"><strong>当前工程物料</strong><button type="button" onClick={()=>saveBom(d.rows,file,digest)}>导出 BOM</button></div>
    <div>{d.rows.length} 个位号 · {d.unbound.length} 个待绑定</div>
    {d.reference&&<p>与 {d.reference.case} 复验样本的设计记录一致（已对齐标题）。当前文件仍需独立 DRC。</p>}
    <details><summary>查看型号和未绑定项</summary>
      {d.rows.map(r=><div key={r.ref} className="cp-mline"><b>{r.ref}</b><span>{r.model}<br/>{r.supplier||'未绑定'} · {r.footprint}</span></div>)}
    </details>
    {same.length>0&&<details><summary>{same.map(a=>a.ref).join('、')} · 有尺寸相符候选</summary>
      <p>Harwin {same[0].mpn} · 2.54 mm 脚距，2.51 × 1.00 mm 焊盘，外跨 5.82 mm。待确认错脚方向、1 脚和立创编号，未写入工程。</p>
      <a href={same[0].drawing} target="_blank" rel="noopener noreferrer">查看厂家图纸 ↗</a></details>}
    {o&&<details><summary>R1 · 起订量与阶梯价对比</summary>
      <p>{o.date} 网页快照 · 仅 {o.mpn}，税费及有效期未知。</p>
      {!n?<p>填写下方套数以查看。</p>:!first?<p>整包数量超过快照库存。</p>:<>
      <p>{n} 套需 {n} 只。最小整包 {first.q} 只，展示小计 ¥{money(first.cost)}。</p>
      {best.cost<first.cost?<p>再看下一档，{best.q} 只共 ¥{money(best.cost)}，比最小整包少 ¥{money(first.cost-best.cost)}，余 {best.q-n} 只。</p>:<p>库存范围内没有总额更低的整包方案。</p>}</>}
      <small>不计入整板总价或已验证降本。</small></details>}
  </section>
}