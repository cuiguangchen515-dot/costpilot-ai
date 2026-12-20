import type {comparePads,compareSchematic} from './pads'
export type Sheet=Awaited<ReturnType<typeof compareSchematic>>
type Result=ReturnType<typeof comparePads>
export type Extra={busy?:boolean,error?:string,data?:Sheet}
const title={PAD_MATCH:'焊盘网名逐字一致',PAD_DIFF:'焊盘归属或网名有差异',PREFIX_ONLY:'网名前缀不同，需复核',BLOCKED:'焊盘证据不完整'}
export function PadCheck({pads,source=false}:{pads:Result,source?:boolean}){
 const sorted=pads.changes.slice().sort((a,b)=>Number(a.reason==='PREFIX')-Number(b.reason==='PREFIX'))
 const first=sorted[0]
 return <div className="pad-check" data-state={pads.status}>
  <div><strong>{title[pads.status]}</strong>　{pads.status}</div>
  {pads.codes.length?<p>{pads.codes.join(' · ')}</p>:<>
   <span>{source?'原理图':'A'} {pads.totalA} 脚　B {pads.totalB} 脚　·　逐字一致 {pads.exact}　·　仅差 / {pads.prefix}　·　其他差异 {pads.different}</span>
   {first&&<details><summary>查看 {sorted.length} 处差异　首项 {first.ref}.{first.pin}　{first.a??'缺失'} → {first.b??'缺失'}</summary>
    <div className="x-over"><table><thead><tr><th>焊盘</th><th>{source?'原理图':'A'}</th><th>B</th><th>类型</th></tr></thead>
    <tbody>{sorted.slice(0,200).map((v,i)=><tr key={i}><td>{v.ref}.{v.pin}</td><td>{v.a??'缺失'}</td><td>{v.b??'缺失'}</td><td>{v.reason}</td></tr>)}</tbody></table></div>
    {sorted.length>200&&<p>此处显示前 200 条，完整记录见 JSON。</p>}
   </details>}
  </>}
 </div>
}
export function SheetCheck({extra,choose}:{extra:Extra,choose:(f?:File)=>void}){
 const data=extra.data
 return <div className="sheet-check">
  <div className="x-bar"><label>可选　核对 B 与嘉立创原理图网表
   <input type="file" aria-label="原理图网表 B" accept=".enet" onChange={e=>{
    const f=e.target.files?.[0];e.target.value='';if(f)choose(f)
   }}/></label>
   {(data||extra.error||extra.busy)&&<button onClick={()=>choose()}>移除网表</button>}
  </div>
  {extra.busy?<p>正在核对…</p>:extra.error?<p role="alert">BLOCKED　{extra.error}</p>:data?
   <div data-sheet={data.status}>
    <p><b>{data.status}</b>　{data.name}　·　来源 ID、通道、器件、封装及符号字段
     {data.pads.codes.length?'未完整核对':data.issues.length?'有 '+data.issues.length+' 处差异':'无差异'}</p>
    {!!data.issues.length&&<details><summary>查看字段差异</summary>
     <p>{data.issues.slice(0,100).map(q=>q.ref+' / '+q.field).join('，')}　完整记录见 JSON。</p></details>}
    <PadCheck pads={data.pads} source/>
   </div>:<span>未选 .enet，未检查原理图。</span>}
 </div>
}
