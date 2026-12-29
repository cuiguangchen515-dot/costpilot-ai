import {useState} from 'react'
import {Diagram,type Drawing} from './Sheet18'
import './compare57.css'

export type Contrast={
 schema:'CP57.1',baselineFile:string,baselinePrice:number,swappedRefs:string[],minRating:number,
 sameFunctionDelta:number,expansionDelta:number,baselineRating:number,targetRating:number,baselineEligible:boolean,
 choices:{brand:string,supplier:string,amount:number|null,reason:string,rating:number}[]
}
const usd=(amount:number)=>(amount/10000).toFixed(4)
export function Breakdown({r}:{r:Contrast}){
 return <div className="n57-cost">
 <h3>同功能核价 · 10 kΩ 电阻</h3>
 <p>基准 {r.baselineFile}　{usd(r.baselinePrice)} USD
 {r.expansionDelta!==0&&<>　扩路差额 {usd(r.expansionDelta)} USD，单独列示</>}</p>
 <div className="rv-scroll"><table><thead><tr><th>品牌与料号</th><th>额定耐压</th><th>元件合计 USD</th><th>候选条件</th></tr></thead>
 <tbody>{r.choices.map(c=><tr key={c.supplier}><td>{c.brand} · {c.supplier}</td><td>{c.rating} V</td>
 <td>{c.amount==null?'—':usd(c.amount)}</td><td>{c.reason==='OK'?'满足条件':c.reason==='RATING'?'低于所选耐压':'缺价或库存不足'}</td></tr>)}</tbody></table></div>
 <p><b>同功能参考差额 {usd(r.sameFunctionDelta)} USD</b>　{r.swappedRefs.join('、')||'保留原用料'}　对比基准的网络和布局一致。</p>
 {r.targetRating!==r.baselineRating&&<p className="n57-notice">电阻额定耐压从 {r.baselineRating} V 改为 {r.targetRating} V。
 {r.baselineEligible?'仅比较所选条件下的标称功能，器件规格存在差异。':'原用料低于所选要求。'}请核对实际规格。</p>}
 <p>按同一份本地美元快照和套数试算。库存、税费和整板报价未核实，不能认定实际降本。</p>
 </div>
}

type Row={ref:string,value:string,supplier:string,model:string}
export function Channel57({drawing,rows,lanes}:{drawing:Drawing,rows:Row[],lanes:string}){
 const [n,select]=useState(lanes.length)
 const [ref,mark]=useState('')
 const anchor=drawing.labels.find(([k,,,v])=>k==='Designator'&&v==='J'+(2*n-1))
 if(!anchor)return null
 const y=anchor[2]-17
 const names=drawing.labels.filter(([k,,py])=>k==='Designator'&&py>=y&&py<y+136)
  .sort((a,b)=>a[1]-b[1]).map(v=>v[3])
 const nets=drawing.labels.filter(([k,,py])=>k==='NET'&&py>=y&&py<y+136)
  .sort((a,b)=>a[1]-b[1]).map(v=>v[3])
 const list=names.map(id=>rows.find(r=>r.ref===id)).filter((r):r is Row=>!!r)
 const active=list.find(r=>r.ref===ref)
 return <section className="n57-read">
 <div className="b30-bar"><b>按通道读原理图</b>
 {[...lanes].map((_,i)=><button key={i} aria-pressed={n===i+1} onClick={()=>{select(i+1);mark('')}}>{'CH'+(i+1)}</button>)}
 <span>{nets.join(' → ')}　共地</span></div>
 <div className="n57-scroll"><Diagram d={drawing} viewport={'68 '+y+' 1032 136'} focus={ref}/></div>
 <div className="b30-bar">{list.map(r=><button key={r.ref} aria-pressed={r.ref===ref}
 onClick={()=>mark(r.ref)}>{r.ref+' · '+r.value}</button>)}</div>
 <p aria-live="polite">{active?active.ref+'　'+active.supplier+'　'+active.model:'选择位号，在上图定位并查看料号。窄屏可横向滚动。'}</p>
 </section>
}
