import './mcu63.css'

export type Pin63={lead:number,port:string,alias:string,net:string,peers:string[]}
export type Delta63={added:string[],removed:string[],pins:Pin63[]}
export const mcuCommands=['PA2 改为 ADC 输入','PA2 改为状态灯','PC4 接 LED','PA2 同时接 ADC 和 LED']
export const mcuReason:Record<string,string>={
 MCU_TEXT:'仅支持本页的 ADC 或状态灯方案。请选择下方指令，其他文字不会自动改板。',
 MCU_SAME:'当前工程已经是这个方案。请选择另一种 PA2 用途。',
 MCU_BLOCKED:'工程未通过核对，请选择本页原样导出的 CP63 文件。',
 PIN_CONFLICT_1:'U1.1 上 PA1 与 PD6 共脚，已分配给串口 RX。',
 PIN_CONFLICT_3:'U1.3 冲突。PA2 不能同时接 ADC 和 LED，请选其一。',
 PIN_CONFLICT_5:'U1.5 已用于 I²C 数据线 SDA。',
 PIN_CONFLICT_6:'U1.6 已用于 I²C 时钟线 SCL。',
 PIN_CONFLICT_7:'U1.7 冲突。PC4 与 PD1 共脚，必须保留 SWIO 调试接口。',
 PIN_CONFLICT_8:'U1.8 上 PD4 与 PD5 共脚，已分配给串口 TX。'
}
export function McuIntro(){
 return <>
  <div className="a60-blocks">
   <div><strong>J1 · 3.3 V 输入</strong>沁恒 CH32V003J4M6 · SOP8</div>
   <div><strong>J2 · UART</strong>PD6 接收 / PD5 发送</div>
   <div><strong>J3 · 单线调试</strong>PD1 保留 SWIO / GND</div>
   <div><strong>J4 · I²C</strong>PC2 时钟 / PC1 数据 · 4.7 kΩ 上拉</div>
  </div>
  <p>选择 PA2 的用途。ADC 版从 J5 引入模拟信号，状态灯版用 R3 和 D1 替换 J5。使用内部时钟，J2 和 J4 共用 J1 地。仅作工程评审，尚未验证固件或实物。</p>
 </>
}
export function Pins63({pins}:{pins:Pin63[]}){
 return <div className="m63">
 <div className="m63-title"><strong>U1 · 封装引脚</strong><small>顶视图 · 1 脚在左上</small></div>
 <div className="m63-map">{[0,7,1,6,2,5,3,4].map(n=>{
  const pin=pins[n],right=n>=4
  return <div key={n} className={(right?'m63-right ':'')+(n===2?'m63-edit':'')}>
   <b>{pin.lead}</b><div><strong>{pin.port} · {pin.net}</strong><small>{pin.alias?'共脚 '+pin.alias+' 停用':'接 '+pin.peers.join(' / ')}</small></div>
  </div>
 })}</div>
 <details><summary>查看引脚、网络和连接位号</summary><div className="rv-scroll"><table>
 <thead><tr><th>物理脚</th><th>使用端口</th><th>停用同脚端口</th><th>网络</th><th>直接连接</th></tr></thead>
 <tbody>{pins.map(p=><tr key={p.lead}><th>{p.lead}</th><td>{p.port}</td><td>{p.alias||'—'}</td><td>{p.net}</td><td>{p.peers.join(' · ')}</td></tr>)}</tbody>
 </table></div></details>
 <small>PD6 / PA1、PD1 / PC4、PD5 / PD4 分别共用同一物理脚。未用的同脚端口需保持高阻，固件配置待核实。</small>
 </div>
}
