import {Routes} from '../stage811/Routes'
import cleaned from './clean89.json'
import {ComparePanel} from './ComparePanel'
import {useMemo,useState} from 'react'
import native from './nativeProjects.json'
import boards from './examples.json'
import catalog from './index.json'
import './explorer.css'
const groups:Record<string,string>={NODE:'采集控制板',BUS:'I²C 传感与扩展',ADC:'八通道 ADC',LDO:'稳压器直导试验'}
const colors=['#ff9d75','#51cad3','#e7c957','#a79afb','#9ecca3','#88baff']
const state=['未指定封装','本地未找到封装','编号集合不同','编号集合一致']
const rows=catalog.records as [number,string,number,string,number][]
type Example=typeof boards[number]
type Pad={net:string,rect:{x1:number,y1:number,x2:number,y2:number}}
type Pair=typeof cleaned.BUS4
const pairs=cleaned as Record<string,Pair|undefined>
function Viewer({b:base}:{b:Example}){
 const rev=pairs[base.name]
 const [useNew,chooseNew]=useState(false),[focus,setFocus]=useState(-1)
 const variant=useNew?rev:undefined
 const b=variant?{...base,...variant.kicad,stack:variant.stack,traces:variant.traces,planes:variant.planes,segments:variant.after}:base
 const mark=rev?.changes[focus]
 const [level,setLevel]=useState(-1),[net,setNet]=useState(''),[notice,say]=useState('')
 const pads=Object.entries(b.pads) as [string,Pad][]
 const nets=Array.from(new Set(pads.map(([,v])=>v.net))).sort()
 const index=(i:number)=>i===1?b.layers-1:i
 const matches=(n:string)=>!net||n===net
 const l=b.stack[level]
 type Asset={file:string,sha256:string,zip:string}
 const state=b.name==='ADC6'?'missing':b.name.startsWith('NODE')||b.name==='LDO2'?'reported':'partial'
 const project=variant?.native??(native as Record<string,(Asset & {operatorReviewed:boolean})|undefined>)[b.name]
 async function save(asset:Asset){
  try{
   const raw=Uint8Array.from(atob(asset.zip),c=>c.charCodeAt(0))
   const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),c=>c.toString(16).padStart(2,'0')).join('')
   if(digest!==asset.sha256)throw Error('hash')
   const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([raw],{type:asset.file.endsWith('.zip')?'application/zip':'application/octet-stream'}))
   a.download=asset.file;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),4000)
   say('已校验并请求下载 '+asset.file)
  }catch{say('校验不可用，请用本机浏览器或 HTTPS 打开。')}
 }
 return <>
 <section className="c89" aria-label="重叠走线检查">
 <div className="x-bar">
  <div><small>走线检查　/　{base.name}　·　{rev?rev.changes.length+' 处重复覆盖':'未发现重复覆盖'}</small>
  <h2>{rev?'同网走线对照':'同网走线检查'}</h2></div>
  {rev&&<div className="x-tools">
    <button aria-pressed={!useNew} onClick={()=>{chooseNew(false);say('')}}>原版 · {rev.before} 段</button>
    <button aria-pressed={useNew} onClick={()=>{chooseNew(true);say('')}}>整理版 · {rev.after} 段</button>
  </div>}
 </div>
 {rev?<><div className="x-tools">{rev.changes.map((c,i)=>
  <button key={i} aria-pressed={focus===i} onClick={()=>{setLevel(0);setNet(focus===i?'':c.net);setFocus(focus===i?-1:i)}}>
  定位 {c.net} · {c.excessMm.toFixed(3)} mm</button>)}</div>
 <p>{mark?'F.Cu　'+mark.points.map(p=>'('+p.join(', ')+')').join(' → ')+' mm。 ':''}
 重复计长 {rev.redundantMm.toFixed(3)} mm。整理版保留分支端点，覆盖范围不变。下方板图和两个工程下载随版本切换。</p></>:
 <p>检查同层、同网、同宽且共线的线段。当前样例保留原版。</p>}
 </section>
 <div className="x-grid">
 <section className="x-view">
 <div className="x-bar"><strong>{b.name} · {variant?"整理版":"原版"}　{b.w} × {b.h} mm</strong>
 <select aria-label="高亮网络" value={net} onChange={e=>{setFocus(-1);setNet(e.target.value)}}><option value="">所有网络</option>{nets.map(n=><option key={n}>{n}</option>)}</select></div>
 <svg viewBox={[-2,-2,b.w+4,b.h+4].join(' ')} aria-label="布线与铜区" role="img">
 <g transform={'translate(0 '+b.h+') scale(1 -1)'}>
 <rect width={b.w} height={b.h} fill="#103432" stroke="#699993" strokeWidth=".14"/>
 {l?.plane&&<path d={b.planes[level]} fill={colors[level]} fillRule="evenodd" opacity={matches(l.plane)?.36:.09}/>}
 {b.traces.map((t,i)=>level===-1||level===index(t.layer)?<polyline key={i} fill="none" opacity={matches(t.net)?.98:.13} stroke={net===t.net?'#fff':colors[index(t.layer)]} strokeWidth={t.width} strokeLinecap="round" strokeLinejoin="round" points={t.points.map(p=>p.join(',')).join(' ')}><title>{t.net}</title></polyline>:null)}
 {b.drills.map((v,i)=><circle key={i} cx={v.at[0]} cy={v.at[1]} r=".345" fill="#092525" stroke={net===v.net?'#fff':'#bfaa73'} strokeWidth=".17" opacity={matches(v.net)?1:.25}><title>{v.net}</title></circle>)}
 {level<1&&pads.map(([id,{rect:r,net:n}])=><rect key={id} x={r.x1} y={r.y1} width={r.x2-r.x1} height={r.y2-r.y1} fill={n===net?'#fff':'#f2cf87'} opacity={matches(n)?1:.18} onClick={()=>{setFocus(-1);setNet(net===n?'':n)}}><title>{id} · {n}</title></rect>)}
 {level<1&&mark&&<g className="c89-marker" pointerEvents="none">
  <line x1={mark.points[0][0]} y1={mark.points[0][1]} x2={mark.points[1][0]} y2={mark.points[1][1]} stroke="#ff4980" strokeWidth=".55" strokeLinecap="round"/>
  {mark.points.map(([x,y],i)=><circle key={i} cx={x} cy={y} r="1.55" fill="none" stroke="#ff85ae" strokeWidth=".12"/>)}
 </g>}
 </g>
 {level<1&&Object.entries(b.labels).map(([s,[x,y]])=><text key={s} x={x} y={b.h-y} fontSize=".96" fontWeight="600" fill="#e3f4ed" dominantBaseline="central" textAnchor="middle">{s}</text>)}
 </svg>
 <div className="x-tools"><button aria-pressed={level===-1} onClick={()=>setLevel(-1)}>走线总览</button>
 {b.stack.map((s,i)=><button key={i} aria-pressed={level===i} onClick={()=>setLevel(i)}><i style={{background:colors[i]}}/>{s.layer}</button>)}</div>
 <p>{l ? l.layer+' · '+l.tracks+' 段走线 · '+(l.plane?l.plane+' 铜区':'信号层') : '总览隐藏铺铜，选择单层查看 Gerber 铜区。点击焊盘可高亮网络。'}</p>
 {net&&<p>{net}　{pads.filter(([,p])=>p.net===net).map(([k])=>k).join('　')}</p>}
 </section>
 <aside><small>KiCad 10　/　离线复检</small><h2>{groups[b.name.slice(0,-1)]}</h2>
 <div className="x-values">{[[b.parts,'器件'],[b.pins,'焊盘'],[b.nets,'网络'],[b.vias,'过孔'],[b.segments,'线段'],[b.layers,'铜层']].map(([v,k])=><div key={k}><strong>{v}</strong>{k}</div>)}</div>
 <p>ERC {b.erc}　DRC {b.drc}　未连接 {b.unconnected}　图板差异 {b.parity}</p>
 <button className="x-save x-kicad" onClick={()=>save(b)}>下载 KiCad 工程 ZIP</button>
 {project ? <div className="x-native"><small>嘉立创 EDA　/　{variant?'S8.10':state==='reported'?'S8.6':'S8.7'}</small>
 <p className="x-verdict" data-state={variant?'web-files':state}>{variant?'整理版 · 前后工程、原理图网表和 BOM 匹配':state==='reported'?'前后工程、网表与 BOM 匹配':state==='partial'?'当前三件匹配 · 历史快照缺失':'ADC6 待补原理图网表与 BOM'}</p>
 {variant?<p>已确认关闭双标签后重开。网页记录两轮 DRC 零错误、飞线零。未附面板截图。下载内容为重铺前的原始输入。</p>:<p>网页两轮 DRC 据记录为零，缺少面板截图。{state==='missing'?'遇到跨标签保存提示，已停止导出。':'下载的是原始样例，未包含重铺结果。'}</p>}
 <button className="x-save" onClick={()=>save(project)}>下载嘉立创工程 EPRO2</button>
 </div> : <p>这组样例仅提供 KiCad 工程，尚无已核验的嘉立创模板。</p>}
 <p role="status">{notice}</p><details><summary>器件与工程摘要</summary><code>{b.file}　{b.sha256}</code>{project&&<code>{project.file}　{project.sha256}</code>}{b.bom.map(([k,v])=><div key={k}>{k}　{v}</div>)}</details>
 <p>KiCad ZIP 直导嘉立创仍有网表兼容问题。下载文件仅供软件评审，未验证实物性能。</p></aside>
 </div>
 <ComparePanel board={b.name} jump={n=>{setFocus(-1);setNet(n);setLevel(-1);document.querySelector('.x-view')?.scrollIntoView({block:'start'})}}/>
 </>
}
export function Explorer(){
 const [custom,setCustom]=useState(false)
 const [group,setGroup]=useState('NODE'),[layers,choose]=useState(6),[word,query]=useState(''),[family,pick]=useState(''),[only,filter]=useState(false)
 const b=boards.find(v=>v.name===group+(group==='LDO'?2:layers))!
 const result=useMemo(()=>rows.filter(([idx,name,,fp,match])=>(!only||match===3)&&(!family||catalog.libraries[idx]===family)&&
 (name+' '+fp+' '+catalog.libraries[idx]).toLowerCase().includes(word.trim().toLowerCase())),[family,word,only])
 return <div className="x84"><small>CostPilot　 /　 S8.12</small><div className="x-bar cp-nav"><h1>多层布线与网表对照</h1>
 <div className="x-tools"><button aria-pressed={!custom} onClick={()=>setCustom(false)}>样例工作台</button>
 <button aria-pressed={custom} onClick={()=>setCustom(true)}>本地走线对照</button></div></div>
 {custom?<Routes/>:<>
 <div className="x-bar"><div className="x-tools">{Object.entries(groups).map(([k,v])=><button aria-pressed={k===group} key={k} onClick={()=>setGroup(k)}>{v}</button>)}</div>
 <div className="x-tools">{(group==='LDO'?[2]:[4,6]).map(n=><button key={n} aria-pressed={b.layers===n} onClick={()=>choose(n===2?layers:n)}>{n} 层</button>)}</div></div>
 <Viewer b={b} key={b.name}/>
 <section className="x-lib"><h2>本地 KiCad 符号索引</h2><p>{catalog.libraries.length} 个符号库　{rows.length.toLocaleString()} 个带引脚条目　{catalog.footprints.toLocaleString()} 份封装文件</p>
 <div className="x-tools"><input type="search" aria-label="检索型号" placeholder="输入型号或封装，如 PCA9536D" value={word} onChange={e=>query(e.target.value)}/>
 <select aria-label="选择库" value={family} onChange={e=>pick(e.target.value)}><option value="">全部库</option>{catalog.libraries.map(l=><option key={l}>{l}</option>)}</select>
 <label><input type="checkbox" checked={only} onChange={e=>filter(e.target.checked)}/> 仅编号集合一致</label></div>
 <p>匹配 {result.length} 条，最多列出前 40 条。编号相同仍需核实引脚功能、尺寸与封装方向。检索条目不代表已支持自动设计。</p>
 <div className="x-over"><table><thead><tr>{['符号','库名','引脚编号数','默认封装','引脚与焊盘'].map(v=><th key={v}>{v}</th>)}</tr></thead>
 <tbody>{result.slice(0,40).map(([i,name,n,fp,m])=><tr key={i+name}><td>{name}</td><td>{catalog.libraries[i]}</td><td>{n}</td><td>{fp||'—'}</td><td>{state[m]}</td></tr>)}</tbody></table></div></section></>}</div>
}
