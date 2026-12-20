import {useState} from 'react'
import evidence from '../pcb/s73-evidence.json'
import records from '../pcb/s7.json'
import type {Board,Layout} from '../pcb/model'
import {Circuit} from './BoardCanvas'
import './pcb.css'
import './s7.css'

export type Row={hashes:Record<string,string>;board:Board&{request:Record<string,number|string>;metrics:{metric:string;target?:number;result:number;unit:string}}
  traces:{net:string;points:number[][];width:number;layer:number}[];vias:{at:number[];net:string}[]
  pads:Record<string,{net:string;rect:{x1:number;x2:number;y1:number;y2:number}}>
  positions:Layout;labels:Record<string,number[]>;pinMap:Record<string,string>;fault:string[]
  simulation:{unit:string;expected:number;measured:number};checks:{parts:number;pins:number;nets:number;mm:number;gerbers:number;erc:number;parity:number;drc:number;unconnected:number;unbound:string[];links:[string,string,number][]}}
const db=records as unknown as Row[][]
const names=['RC 低通','LDO 电源','555 振荡器','同相运放','LED 限流','MCU 最小系统']
const desc=['一阶低通，未接额外负载','3.3 V 输入，1.8 V 输出','双电阻定时，独立输出端','同相输入 0.4 V，电源 3.3 V','串联电阻，正向压降按给定值','ATtiny84A，内部时钟，双排接口引出 ISP']
const limits=['线性 RC 交流分析','理想压降损耗，不含稳压器动态','迟滞开关近似，未使用 555 芯片模型','理想受控源，不覆盖带宽与饱和','固定正向压降，不含温漂','只验证复位上拉拉低电流，不含固件或启动']
const unit:Record<string,string>={vin:'输入电压 / V',vout:'输出电压 / V',mA:'电流 / mA',vf:'正向压降 / V',signal:'信号 / V',clock:'时钟',interface:'接口',hz:'目标频率 / Hz',gain:'目标增益'}
export function ValidationReport(){
 const [number,setNumber]=useState(0),[variant,setVariant]=useState(0),[focus,setFocus]=useState(''),[fault,setFault]=useState(false)
 const row=db[number][variant],b=row.board,m=b.metrics,c=row.checks,s=row.simulation
 const test={...row.pinMap}
 if(fault){test[row.fault[0]]=row.fault[1];if(number===4)test['D1.2']='GND'}
 const diff=Object.keys(test).filter(k=>test[k]!==row.pinMap[k])
 const recorded=evidence[b.name as keyof typeof evidence]
 const web=!fault && !variant && recorded && Object.entries(recorded.reference).every(([k,v])=>row.hashes[k]===v) ? recorded : null
 const operator=web?.operatorReport
 function select(i:number,j:number){setNumber(i);setVariant(j);setFault(false);setFocus('')}
 function download(){
   const a=document.createElement('a')
   a.href=URL.createObjectURL(new Blob([JSON.stringify({sample:b.name,variant,request:b.request,observed:test,diff,simulationOnly:fault,reference:row,status:diff.length?'BLOCKED':'OFFLINE_FIXTURES_MATCH',native:fault?'SIMULATED':web?'FILES_MATCH':'NOT_RUN',nativeEvidence:web,release:false},null,2)],{type:'application/json'}))
   a.download='CP7_'+b.name+'_'+(variant?'B':'A')+(fault?'_BLOCKED':'')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
 }
 return <div className="cp456 s7"><header><div><small>COSTPILOT　/　07.3　　六类电路验证</small><h1>电路验证报告</h1></div><button onClick={download}>导出当前核验 JSON ↓</button></header>
 <nav>{names.map((name,i)=><button key={name} aria-pressed={number===i} onClick={()=>select(i,variant)}>{name}</button>)}</nav>
 <div className="cp456-grid"><section>
 <div className="cp456-bar"><button aria-pressed={!variant} onClick={()=>select(number,0)}>A 基准需求</button><button aria-pressed={!!variant} onClick={()=>select(number,1)}>B 参数变体</button><span>{c.parts} 器件 · {c.pins} 焊盘 · {c.nets} 网络</span></div>
 <Circuit row={row} focus={focus} pick={v=>setFocus(v===focus?'':v)}/>
 <p>{focus?<><b>{focus}</b>　{Object.keys(row.pinMap).filter(k=>row.pinMap[k]===focus).join('　')}</>:'点击焊盘或网络名高亮。实线为顶层，虚线为底层。图示保留原始方案，隐藏铺铜。'}</p>
 <div className="s7-inject"><button onClick={()=>setFault(v=>!v)}>{fault?'恢复连接':'模拟错接'}</button><span role="status">{diff.length?'BLOCKED　'+diff.map(k=>k+'　'+row.pinMap[k]+' → '+test[k]).join('，'):'MATCH　'+c.pins+' 个引脚网络一致'}</span></div>
 <p>错接只作用于核验副本。切换样本时自动恢复。</p>
 </section><aside>
 <small>01　需求与计算</small><h3>{names[number]}</h3><p>{desc[number]}</p>
 {Object.entries(b.request).filter(([k])=>unit[k]).map(([k,v])=><div className="s7-row" key={k}><span>{unit[k]}</span><b>{v}</b></div>)}
 <div className="cp456-number">{Number(m.result.toFixed(4))} <span>{m.unit}</span></div><p>{m.metric}</p><hr/>
 <small>02　KiCad 归档检查</small>
 <div className="cp456-stats">{[['ERC',c.erc],['DRC',c.drc],['未连接',c.unconnected],['图板差异',c.parity]].map(([k,v])=><div key={k}>{k}<strong>{v}</strong></div>)}</div>
 <p>铜线合计 {c.mm.toFixed(2)} mm · 过孔 {row.vias.length} 个 · 孔径 0.52 mm<br/>双层板 · {c.gerbers} 份 Gerber · 已校验钻孔与贴装数据</p><hr/>
 <small>03　ngspice 局部模型</small><h3>{Number(s.measured.toPrecision(6))} {s.unit}</h3><p>{limits[number]}</p>
 <hr/><small>04　嘉立创专业版 · 原生工程</small>
 <div className="s73-result">
 {web?<><h3>文件核验一致</h3>
 <p>{web.parts} 个器件 · {web.pins} 个引脚 · {web.nets} 个网络<br/>属性差异 {web.attributeDelta.length} 项 · 双面 GND 已填充</p>
 {operator&&<p>Muse 复核单 · {operator.editor}<br/>首次及重开后 DRC 错误均为 0，飞线均为 0。未附 DRC 面板截图。</p>}
 <details><summary>查看回传文件 SHA-256</summary><code>after.epro2<br/>{web.after}<br/>after.enet<br/>{web.enet}</code></details></>:<p>{fault?'当前显示模拟错接，原生工程结论不适用。':variant?'B 组仅完成离线验证，未在嘉立创网页测试。':'当前样本未匹配到原生回传证据。'}</p>}
 </div>
 <div className="cp456-warn">简化封装与无源引脚仅用于工程检查。未做实物测试，禁止直接投产。</div>
 </aside></div>
 <section className="cp456-info"><h3>器件与引脚</h3><p>关键焊盘中心距离　{c.links.map(([a,z,d])=>a+' → '+z+'　'+d+' mm').join('　·　')}</p>
 <div style={{overflowX:'auto'}}><table><thead><tr>{['位号','功能','型号或规格','标称值','供货编号','引脚 → 网络'].map(k=><th key={k}>{k}</th>)}</tr></thead>
 <tbody>{b.parts.map(p=><tr key={p.ref}><td>{p.ref}</td><td>{p.group}</td><td>{p.mpn}</td><td>{(p as typeof p & {value:string}).value}</td><td>{p.supplier==='UNBOUND'?'待绑定':p.supplier}</td><td>{p.pads.map(t=>t.id+' → '+t.net).join('　')}</td></tr>)}</tbody></table></div></section>
 </div>
}
