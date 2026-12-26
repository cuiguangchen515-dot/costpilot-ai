import './origin39.css'
export const policyLabels={cost:'最低成本',domestic:'国产优先',strict:'纯国产',reliability:'高可靠性'}
export type Policy=keyof typeof policyLabels
export type Identity={brandName:string,region:string,brandSource?:string,resistorVoltage?:number}
export type Census={total:number,mainland:number,taiwan:number,unknown:number,percent:number,allMainland:boolean,
 byCode:Record<string,Identity & {refs:string[]}>}
const help:Record<Policy,string>={
 cost:'优先选择已计价物料小计最低的组合，同价时尽量保留原料号。',
 domestic:'优先增加大陆品牌位号，数量相同再比价。缺货或缺价时保留可用替代，并列出未覆盖位号。',
 strict:'所有位号都必须核实为中国大陆品牌。未绑定、来源不明或没有大陆候选的器件会阻止应用，不自动切换策略。',
 reliability:'电阻额定电压须达到 75 V。按库存可覆盖的整批数从少到多逐项比较，优先提高最紧缺物料的余量，平局再比价。库存快照不能证明长期供货，筛选结果不代表可靠性认证。'}
export const regionName=(k:string)=>k==='MAINLAND'?'中国大陆':k==='TAIWAN'?'中国台湾':'来源待核实'
export const uncovered=(s:Census)=>Object.values(s.byCode).filter(x=>x.region!=='MAINLAND').flatMap(x=>x.refs).sort().join('、')
export function OriginPanel({summary:s,mode,select,download}:{summary:Census,mode:Policy,select:(m:Policy)=>void,download:()=>void}){
 return <div className="origin39">
 <div className="o39-summary"><div><b>当前工程 · 大陆品牌位号占比</b><div className="o39-ratio">{s.percent.toFixed(2)}% <small>{s.mainland} / {s.total} 个位号</small></div></div>
 <div className="o39-dist"><div className="o39-bar" aria-hidden="true">{Array.from({length:s.total},(_,i)=><i key={i} className={i<s.mainland?'o39-cn':i<s.mainland+s.taiwan?'o39-tw':''}/>)}</div>
 <div className="o39-key"><span>大陆 {s.mainland}</span><span>台湾 {s.taiwan}</span><span>待核实 {s.unknown}</span></div></div></div>
 <details><summary>逐位号核对品牌来源</summary>
 <p>按品牌起源统计，分母含所有未绑定接插件。厚声按台湾起源记录。立创料号和报价渠道不能证明生产地，本批生产地和实际采购渠道均未核实。</p>
 <div className="rv-scroll"><table><thead><tr><th>位号</th><th>立创编码</th><th>品牌依据</th><th>品牌起源</th><th>生产地</th></tr></thead><tbody>
 {Object.entries(s.byCode).map(([code,x])=><tr key={code}><td>{x.refs.join(' ')}</td><td>{code}</td><td>{x.brandSource?<a href={x.brandSource} target="_blank" rel="noreferrer">{x.brandName} ↗</a>:x.brandName}</td><td>{regionName(x.region)}</td><td>待核实</td></tr>)}</tbody></table></div>
 <button onClick={download}>导出品牌统计</button></details>
 <div className="o39-tabs" role="group" aria-label="组合选型策略">{(Object.keys(policyLabels) as Policy[]).map(k=>
 <button key={k} aria-pressed={mode===k} onClick={()=>select(k)}>{policyLabels[k]}</button>)}</div>
 <p>{help[mode]}</p>
 {mode==='strict'&&s.unknown>0&&<p className="o39-note">尚未绑定的位号　{Object.values(s.byCode).filter(x=>x.region==='UNKNOWN').flatMap(x=>x.refs).join('、')}。报价试算不会将它们计为国产。</p>}
 </div>
}
