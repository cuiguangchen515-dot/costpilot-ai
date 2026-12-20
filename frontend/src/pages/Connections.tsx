import {useState} from 'react'

type Module = {page:number;profile:string;input:string;output:string|null;shared:boolean}
type Group = {name:string;shared:boolean;endpoints:{page:number;local:string;netId:string}[];pins:{page:number;ref:string;id:string}[]}
export type Composition = {id:string;sharedPages:number[];modules:Module[];nets:Group[];pinCount:number;localNetCount:number}
const names:Record<string,string>={'3V3':'3.3 V 稳压','1V8':'1.8 V 稳压','555':'555 闪烁 LED'}
const labels:Record<string,string>={EXT_5V:'外部 5 V',COMMON_GND:'公共地'}
const rails=[{name:'EXT_5V',x:57,color:'#b45215'},{name:'COMMON_GND',x:143,color:'#0c756a'}]

export function connectionCsv(model:Composition){
  const rows=[['系统网络','范围','图页','页内网络','引脚','引脚 ID']]
  for(const net of model.nets)for(const pin of net.pins){
    const end=net.endpoints.find(v=>v.page===pin.page)!
    rows.push([net.name,net.shared?'跨页':'页内','P'+pin.page,end.local,pin.ref,pin.id])
  }
  return '\uFEFF'+rows.map(row=>row.map(t=>'"'+t.replace(/"/g,'""')+'"').join(',')).join('\r\n')
}

function Diagram({model,active}:{model:Composition;active:string}){
  const height=64+model.modules.length*86
  return <svg role="img" aria-label="模块输入和独立输出连接图" viewBox={`0 0 580 ${height}`}>
    {model.sharedPages.length>0&&rails.map(({x,color,name},j)=><g key={name} opacity={active&&active!==name ? 0.38 : 1}>
      <text x={x} y="26" textAnchor="middle" fontWeight="bold" fill={color}>{labels[name]}</text>
      <path d={`M${x} 36V${86*Math.max(...model.sharedPages)+j*28-4}`} stroke={color} strokeWidth="2.6"/>
    </g>)}
    {model.modules.map(m=>{
      const y=86*m.page+10
      const localActive=active.startsWith('P'+m.page+'.')
      return <g key={m.page}>
        <rect x="241" y={y-32} width="195" height="64" rx="7" stroke={localActive?'#1b6c9d':'#c4d5e2'} fill={localActive?'#e5f2ff':'#f3f8fa'}/>
        <text x="259" y={y-5} fontWeight="bold" fill="#123448">P{m.page}　{names[m.profile]}</text>
        <text x="259" y={y+17} fill="#536c7b" fontSize="12">{m.shared?'共用输入与地线':'独立供电'}</text>
        {m.shared?rails.map(({x,name,color},j)=>{
          const ty=y-14+j*28
          return <g key={name} opacity={active&&active!==name ? 0.38 : 1}>
            {!j&&<path d={`M135 ${ty}q8 -14 16 0`} stroke="white" strokeWidth="7" fill="none"/>}
            <path d={j?`M${x} ${ty} H241`:`M${x} ${ty} H135q8 -14 16 0H241`} fill="none" stroke={color} strokeWidth={active===name?3:2}/>
            <circle cx={x} cy={ty} r="4" fill={color}/>
            <text x="231" y={ty-5} fontSize="11" fill={color} textAnchor="end">{j?'GND':m.input}</text>
          </g>
        }):<text x="230" y={y-5} fontSize="12" fill="#586d81" textAnchor="end">P{m.page}.{m.input}<tspan x="230" dy="19">P{m.page}.GND</tspan></text>}
        {m.output&&<g>
          <path d={`M436 ${y}h36`} stroke="#42608b" strokeWidth="2"/>
          <circle cx="472" cy={y} r="3.5" stroke="#42608b" strokeWidth="2" fill="white"/>
          <text x="483" y={y+4} fontSize="12" fill="#244879">P{m.page}.{m.output}</text>
        </g>}
      </g>
    })}
  </svg>
}

export function Connections({model,apply,locate,save,busy}:{model:Composition;apply:(selection:number[])=>void;
  locate:(page:number,local:string)=>void;save:(name:string,data:string,type:string)=>void;busy:boolean}){
  const [selection,set]=useState(model.sharedPages)
  const [active,pick]=useState('')
  const dirty=selection.join()!==model.sharedPages.join()
  const group=model.nets.find(n=>n.name===active)
  const all=model.modules.map(m=>m.page)
  return <section className="s36">
    <h2>模块连接</h2>
    <p>勾选要共用外部 5 V 和地线的图页，再应用连接。未选页保持独立。输出端与内部信号按页隔离。</p>
    <div className="s36-choices">{model.modules.map(m=><label key={m.page}>
      <input type="checkbox" checked={selection.includes(m.page)} disabled={busy} onChange={e=>{
        set(e.target.checked?[...selection,m.page].sort((a,b)=>a-b):selection.filter(n=>n!==m.page))
      }}/> P{m.page}　{names[m.profile]}</label>)}</div>
    <div className="s34-bar">
      <button disabled={busy||all.length<2} onClick={()=>set(all)}>全选</button>
      <button disabled={busy} onClick={()=>set([])}>清空选择</button>
      <button className="s36-apply" disabled={busy||!dirty||selection.length===1} onClick={()=>apply(selection)}>
        {selection.length?'应用连接':'恢复各页独立'}</button>
      <span role="status">{selection.length===1?'共用电源至少需要两页。':dirty?'尚未应用，下方显示当前方案。':model.sharedPages.length?model.sharedPages.length+' 页共用电源':'全部图页独立'}</span>
    </div>
    <div className="s36-grid">
      <div className="s36-figure"><Diagram model={model} active={active}/>
        <p>连接图只表示逻辑关系。外部 5 V 为样例假设，未核算供电余量或进行原生跨页 DRC。</p></div>
      <div className="s36-nets"><strong>{model.localNetCount} 个页内网络 → {model.nets.length} 个系统网络 · {model.pinCount} 脚</strong>
        <p>选择网络查看引脚，点击页内网络跳转到对应图纸。</p>
        <div className="s34-bar">{model.nets.map(n=><button key={n.name} aria-pressed={active===n.name}
          onClick={()=>pick(active===n.name?'':n.name)}>{labels[n.name]||n.name} · {n.pins.length}</button>)}</div>
        {group&&<div>{group.endpoints.map(e=><div className="s36-end" key={e.netId}>
          <button onClick={()=>locate(e.page,e.local)}>P{e.page}.{e.local} ↗</button>
          <span>{group.pins.filter(p=>p.page===e.page).map(p=>p.ref).join('　')}</span></div>)}</div>}
      </div>
    </div>
    <footer><span>只导出已应用的逻辑连接，不写入 EDA。</span>
      <button disabled={dirty||busy} onClick={()=>save('S36-connections.csv',connectionCsv(model),'text/csv;charset=utf-8')}>导出引脚连接 CSV</button>
      <button disabled={dirty||busy} onClick={()=>save('S36-connections.json',JSON.stringify(model,null,2),'application/json')}>导出连接 JSON</button></footer>
  </section>
}
