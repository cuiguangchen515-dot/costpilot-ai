import {useState} from 'react'
import {encoded,rpc,Stock} from './Stock'
import {BoardDrawing,type Board} from './CircuitPCB'
import {SymbolView,type Part} from './Schematic'
import './custom.css'

type Spec={width:number,height:number,qty:number,csv:string}
type Result={checks:Checks,board:Board,parts:Part[],canvas:{heads:{x:number,y:number,title:string}[],width:number,height:number},nativeFile:string,archive:string,sha256:string}
type Props={save:(name:string,data:Blob)=>void}
type Checks={
 sensor?:{profile:string,protocol:string,hardware:string,accuracy?:{cases:unknown[]},transient?:{humidity:{rh:number}[],thermal:{temperature:number}[]},devices:{ref:string,clearance?:{status:string,outwardSegments:number},cap:string|null,distanceMm:number|null,issues:string[]}[],vectors:{inputC:number,inputRH:number,decodedC:number,decodedRH:number,frame:string}[]}|null,
 digest:string,
 catalog:{total:number,candidates:number,rows:{ref:string,value:string,package:string,status:string,mpn:string,code:string,url:string}[]},
 simulation:{status:string,unmodeled:string[],interfaceOnly?:Record<string,string>,modeled?:string[],values?:Record<string,number>,limits?:Record<string,[number,number]>},
 routing:{score:number,lengthMm:number,alignedPercent:number,relocated:unknown[],remainingLabelConflicts:number}
}
function Diagnostics({checks,save}:Props&{checks:Checks}){
 const {catalog:c,simulation:s,routing:q}=checks
 const status=s.status==='PASS'?'参考模型通过':s.status==='PARTIAL'?'仅部分模块通过':'未覆盖电气模型'
 return <details className="gen-report"><summary>仿真 · {status}　布局 {q.score}/100　候选料号 {c.candidates}/{c.total}</summary>
  <p>双层低速评审 · 走线 {q.lengthMm} mm，器件对齐 {q.alignedPercent}%，移动 {q.relocated.length} 处位号，剩余丝印框冲突 {q.remainingLabelConflicts} 处。评分由对齐、线长和过孔密度组成，不能代替原生 DRC。</p>
  {s.modeled&&<p>电气模型 {s.modeled.length} 个位号 · 接口检查 {Object.keys(s.interfaceOnly||{}).length} 个位号 · 未覆盖 {s.unmodeled.length} 个位号</p>}
  {Object.entries(s.interfaceOnly||{}).map(([ref,note])=><p key={ref}>{ref}　{note}</p>)}
  {!!s.unmodeled.length&&<p>未仿真位号　{s.unmodeled.join('、')}</p>}
  {checks.sensor&&<section><h4>{checks.sensor.profile} · 校准态协议仿真 {checks.sensor.protocol}</h4>
  <p>0x38 · 通电 100 ms 后读状态，等待 10 ms 后触发，检查忙状态、20 位转换与 CRC-8。结果仅对应数字行为模型，未测量实物精度。</p>
  {checks.sensor.devices.map(d=><p key={d.ref}>{d.ref} · {d.cap?d.cap+' 去耦焊盘间距 '+d.distanceMm+' mm':'未识别 10 µF 去耦'} · {d.issues.join(' / ')||'标称值检查通过，仍需核准'}{d.clearance?.status==='CLEAR'?' · 底部走线与过孔避让已核，覆铜待查':''}</p>)}
  {checks.sensor.accuracy&&<p>25 °C、50% RH、3.3 V 非凝露条件下，按典型偏差 ±0.3 °C 和 ±2% RH 注入 {checks.sensor.accuracy.cases.length} 组数据，检查编码、传输与解码。未校准实物。</p>}
  {checks.sensor.transient&&<p>一阶响应模拟 · 25 °C 下湿度从 30% 跳至 70%，8 秒后读数 {checks.sensor.transient.humidity[2].rh.toFixed(2)}% RH。温度从 20 升至 30 °C，5 秒时两种导热情景为 {checks.sensor.transient.thermal[5].temperature.toFixed(2)} 至 {checks.sensor.transient.thermal[1].temperature.toFixed(2)} °C。芯片内部精度未验证。</p>}
  <table><thead><tr><th>输入 °C / %RH</th><th>解码 °C / %RH</th><th>七字节帧</th></tr></thead>
  <tbody>{checks.sensor.vectors.map(v=><tr key={v.frame}><td>{v.inputC} / {v.inputRH}</td><td>{v.decodedC} / {v.decodedRH}</td><td><code>{v.frame}</code></td></tr>)}</tbody></table></section>}
  {s.values&&<><p>ngspice · 25 °C 标称模型。board_ 表示 J1 基础板共用 3.3 V 电源的联合测试，其余为独立激励。电压 V，电流 A，rise 为秒（电源流出为负），pp 为峰峰值，gain 为直流比。未验证真实器件、时序或容差。</p>
  <table><thead><tr><th>节点 / 指标</th><th>测量</th><th>允许范围</th></tr></thead>
   <tbody>{Object.entries(s.values).map(([k,v])=><tr key={k}><td>{k}</td><td>{+v.toPrecision(6)}</td><td>{s.limits?.[k].map(x=>+x.toPrecision(5)).join(' 至 ')}</td></tr>)}</tbody></table></>}
  <p>候选按标称与封装筛选，尚未核准。请复核数据手册、脚序、额定值和库存。核价表不会自动采纳。</p>
  <table><thead><tr><th>位号</th><th>标称 / 封装</th><th>候选型号</th><th>商城</th></tr></thead>
  <tbody>{c.rows.map(a=><tr key={a.ref}><td>{a.ref}</td><td>{a.value} · {a.package}</td><td>{a.mpn||'待选'}</td>
    <td>{a.url?<a target="_blank" rel="noopener noreferrer" href={a.url}>{a.code}</a>:a.code?a.code+' 停售':'未绑定'}</td></tr>)}</tbody></table>
  <button onClick={()=>save('Checks_'+checks.digest.slice(0,12)+'.json',new Blob([JSON.stringify(checks,null,2)],{type:'application/json'}))}>下载联合检查报告</button>
 </details>
}
const header='ref,value,package,pins,x,y,angle'
const initial={width:40,height:30,qty:100,csv:header+'\n'}
const blob=(s:string)=>new Blob([Uint8Array.from(atob(s),x=>x.charCodeAt(0))],{type:'application/octet-stream'})
export function CustomBoard({save}:Props){
 const [mods,G]=useState<string[]>([])
 const [spec,S]=useState<Spec>(initial),[res,R]=useState<Result>(),[net,N]=useState(''),[layer,L]=useState(0)
 const [tab,T]=useState('PCB'),[busy,B]=useState(false),[err,E]=useState(''),[note,M]=useState('')
 const [native,A]=useState<File>(),[enet,H]=useState<File>(),[zoom,Z]=useState(100)
 const b=res?.board
 const reset=()=>{R(undefined);N('');E('');M('');A(undefined);H(undefined);L(0);T('PCB');Z(100)}
 const set=(d:Partial<Spec>)=>{reset();S({...spec,...d})}
 const pick=(n:string)=>N(n===net?'':n)
 async function invoke(fn:()=>Promise<void>){
  if(busy)return
  B(true);E('');M('')
  try{await fn()}catch(e){E((e as Error).message)}finally{B(false)}
 }
 function example(i:number){
  if(spec.csv.trim()!==header&&!confirm('用示例替换编辑区内容？请先保存需要的资料。'))return
  return invoke(async()=>{
    const v=(await rpc({op:'custom',action:'examples'})).examples[i]
    set({csv:v.csv,qty:v.qty,width:v.width,height:v.height})
  })
 }
 function open(file:File){
  if(spec.csv.trim()!==header&&!confirm('导入将替换当前输入，是否继续？'))return
  return invoke(async()=>{
    if(file.size>1000000||!file.size)throw Error('请选择 1 MB 以内的非空文件。')
    const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())
    if(/\.enet$/i.test(file.name)){
     const r=await rpc({op:'custom',action:'enet',text})
     set({csv:r.csv});M('已导入连接，板框请另填。'+r.warnings.join('；'))
    }else if(/\.json$/i.test(file.name)){
     const v=JSON.parse(text)
     if(!v||typeof v.csv!=='string'||![v.width,v.height,v.qty].every(Number.isInteger)||Object.keys(v).length!==4)throw Error('请选择网表画板保存的输入 JSON。')
     set(v)
    }else set({csv:text})
  })
 }
 function run(){reset();return invoke(async()=>{
  const r=await rpc({op:'custom',action:'build',spec})
  if(!r.board||r.board.approvedForFabrication!==false||r.board.release!==false||r.board.unconnected!==0||!r.archive||!r.nativeFile)throw Error('板上连接检查未通过。')
  R(r)
 })}
 function verify(f:File){return invoke(async()=>{
  const r=await rpc({op:'custom',action:'verify',spec,verify:await encoded(f,3000000)})
  if(r.checked?.sha256!==res?.sha256||r.checked?.digest!==b?.digest)throw Error('文件不符。')
  M('本次评审包回读一致 · '+r.checked.files+' 件')
 })}
 function compareContent(f:File){return invoke(async()=>{
  const r=await rpc({op:'custom',action:'compare',spec,verify:await encoded(f,3000000)})
  const c=r.comparison
  if(c?.engineering!=='MATCH'||c.digest!==b?.digest)throw Error('工程内容不符。')
  M('工程内容一致 · '+c.files+' 件 · '+(c.byteMatch?'压缩包字节一致':'压缩包字节不同')+
    (c.legacyQuote?' · 旧版询价模板，核价前请重新导出。':'')+' · 仅比对内容，未认证来源。')
 })}
 function compare(){return invoke(async()=>{
  if(!native||!enet)throw Error('请配对选择工程和网表。')
  const r=await rpc({op:'custom',action:'native',spec,native:await encoded(native,1500000),enet:await encoded(enet,1000000)})
  if(r.native?.status!=='MATCH'||r.digest!==b?.digest)throw Error('原生配对未通过。')
  M('另存工程和网表匹配，仍需人工完成原生 ERC 与双轮 DRC。')
 })}
 return <section className="pl gen"><div className="pl-top"><div><h2>网表画板</h2><p>按引脚连接生成双层低速板 · 预览与工程评审</p></div>
  <button className="cp-outline" disabled={busy} onClick={()=>save('input.json',new Blob([JSON.stringify(spec,null,2)],{type:'application/json'}))}>保存输入</button></div>
  <fieldset disabled={busy} className="gen-form">
   <div className="pl-actions">{['RC 滤波','温湿度接口','双路指示开关'].map((x,i)=><button key={x} onClick={()=>example(i)}>{x}</button>)}
   <label>导入 CSV / JSON / .enet<input type="file" aria-label="导入网表" accept=".csv,.json,.enet" onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void open(f)}}/></label></div>
   <div className="gen-fields">{[['rc','RC 滤波'],['sensor','I²C 温湿度'],['led','指示驱动'],['uart','UART 引出'],['supply','电源 RC 滤波'],['thermistor','NTC 采样'],['sink','NMOS 开漏'],['rx5','5 V → 3.3 V 分压'],['invert','3.3 V NMOS 反相器']].map(([key,title])=><label key={key}>
     <input type="checkbox" checked={mods.includes(key)} onChange={e=>G(e.target.checked?[...mods,key]:mods.filter(v=>v!==key))}/>{title}</label>)}
     <button disabled={!mods.length} onClick={()=>{
       if(spec.csv.trim()!==header&&!confirm('用模块组合替换当前接线和尺寸？'))return
       void invoke(async()=>{const r=await rpc({op:'custom',action:'modules',modules:mods});set({...r.spec,qty:spec.qty})})
     }}>组合为接线表</button></div><p>模块组合均需本机 ngspice。基础模块经 J1 接主机，后五项经 J3 引出。DIN 输入，INV 在 100 pF 参考负载下验证。TX5 为 5 V 输入，RX33 仅限高阻接收。混合时 V33 共用同一电源，勿重复供电。</p>
   <div className="gen-fields">{(['width','height','qty'] as const).map((k,i)=><label key={k}>{['板宽 mm','板高 mm','数量'][i]}<input type="number" aria-label={k} value={spec[k]||''} onChange={e=>set({[k]:Number(e.target.value)})}/></label>)}
   <button className="cp-primary" onClick={run}>{busy?'正在处理…':'生成原理图与 PCB'}</button></div>
   <label>器件与连接表<textarea aria-label="器件与连接表" rows={8} spellCheck={false} value={spec.csv} onChange={e=>set({csv:e.target.value})}/></label>
   <details><summary>查看填写规则与封装清单</summary>
   <p>每行填写位号、型号、候选封装、按脚号升序排列的网络、X、Y、角度。脚之间用空格，可写 SDA:DATA，确认未接填 NC。未知的 ? 必须人工补全。单端网会阻断。</p>
   <p>位号前缀 U R C D L Q J F SW BZ。封装 0402、0603、0805、1206、SOD123、SW2、SOT23、SOT23-5、AHT20、HDR2 至 HDR12、DIP / SOIC / TSSOP 后接 8、14 或 16。脚序必须查实。</p>
   <p>整数边长 18–90 mm，面积上限 5000 mm²。2–40 个器件、最多 150 个焊盘。锁位以左上角为原点，Y 向下，角度为 0 / 90 / 180 / 270。自动布局请保留最后三个空列。</p></details>
  </fieldset>
  {(err||note)&&<div role="status" className={'pl-msg'+(err?' pl-error':'')}>{err||note}</div>}
  {res&&b&&<div className="pl-panel br">
    <div className="br-stats">{[['器件',b.parts.length],['焊盘',b.pads.length],['网络',Object.keys(b.nets).length],['过孔',b.vias.length],['本地未连',b.unconnected],['异网间距下界',b.minGap+' mm']].map(([k,v])=><div key={k}><small>{k}</small><b>{v}</b></div>)}</div>
    <Diagnostics checks={res.checks} save={save}/>
    <nav>{['PCB','原理图','现货核价','导出与复核'].map(t=><button key={t} aria-pressed={tab===t} onClick={()=>T(t)}>{t}</button>)}</nav>
    <div hidden={tab!=='现货核价'}><Stock input={{op:'custom',action:'stock',spec}} save={save}/></div>
    {(tab==='PCB'||tab==='原理图')&&<>
     <div className="sc-actions">{tab==='PCB'&&['双层','顶层','底层'].map((t,i)=><button key={t} aria-pressed={i===layer} onClick={()=>L(i)}>{t}</button>)}
      <select aria-label="高亮网络" value={net} onChange={e=>N(e.target.value)}><option value="">全部网络</option>{Object.keys(b.nets).map(n=><option key={n}>{n}</option>)}</select>
      <button onClick={()=>Z(Math.max(100,zoom-50))}>缩小</button><button onClick={()=>Z(100)}>{zoom}%</button><button onClick={()=>Z(Math.min(400,zoom+50))}>放大</button></div>
     {tab==='PCB'?<BoardDrawing b={b} layer={layer} net={net} pick={pick} zoom={zoom}/>:<div className="br-scroll"><svg role="img" aria-label="网表原理图" style={{width:zoom+'%',minWidth:500}} viewBox={'0 0 '+res.canvas.width+' '+res.canvas.height} fill="#183751" fontFamily="Consolas, monospace" dominantBaseline="middle">
     {res.canvas.heads.map(h=><text key={h.title} x={h.x} y={h.y} fontSize={14}>{h.title}</text>)}
     {res.parts.map(a=><SymbolView key={a.ref} a={a} focus={net} choose={pick}/>)}</svg></div>}
     <p>{net?net+'　'+b.nets[net].join(' · '):b.tracks.length+' 段走线 · '+b.length+' mm · 点击网络查看相连引脚'}</p></>}
    {tab==='导出与复核'&&<fieldset disabled={busy} className="gen-form">
      <div className="sc-actions"><button className="cp-primary" onClick={()=>save(b.filename,blob(res.nativeFile))}>下载嘉立创工程</button>
      <button onClick={()=>save('Review_'+b.digest.slice(0,12)+'.zip',blob(res.archive))}>下载评审包</button>
      <label>复核本次原包<input type="file" aria-label="复核本次原包" accept=".zip" onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void verify(f)}}/></label>
      <label>跨环境比对内容<input type="file" aria-label="跨环境比对内容" accept=".zip" onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void compareContent(f)}}/></label></div>
      <p>本机生成的评审包 SHA-256　{res.sha256}</p>
      <div className="gen-fields"><label>嘉立创另存工程<input type="file" accept=".epro2" onChange={e=>{M('');E('');A(e.target.files?.[0])}}/></label>
      <label>配套网表<input type="file" accept=".enet" onChange={e=>{M('');E('');H(e.target.files?.[0])}}/></label>
      <button disabled={!native||!enet} onClick={compare}>核对原生文件</button></div></fieldset>}
    <p>候选封装 · 仅核对输入连接与基本几何。仿真范围见联合报告。尚需原生 ERC / DRC 和制造审核，禁止投板。</p>
   </div>}
 </section>
}
