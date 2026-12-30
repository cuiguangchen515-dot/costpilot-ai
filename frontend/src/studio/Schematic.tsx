import {useState} from 'react'
import './schematic.css'

type Pin={ncReason:string,num:string,label:string,x:number,y:number,net:string,side:number}
export type Part={package:string,landCount:number,ref:string,value:string,pins:Pin[],kind:string,x:number,y:number,w:number,h:number}
type Sheet={digest:string,parts:Part[],nets:Record<string,string[]>,notes:string[],pins:number,
  filename:string,sha256:string,canvas:{heads:{title:string,x:number,y:number}[],width:number,height:number}}
type Result={sheet:Sheet,archive:string}
type Props={plan:{digest:string,selected:string},blocked:boolean,save:(name:string,b:Blob)=>void}

export function SymbolView({a,focus,choose}:{a:Part,focus:string,choose:(s:string)=>void}){
  const block=a.kind==='block'
  return <g transform={'translate('+a.x+' '+a.y+')'} textAnchor="middle">
    <title>{a.ref+' · '+a.value}</title>
    {a.kind==='cap'?<path d="M-15 0H-3M-3 -10V10M3 -10V10M3 0H15" stroke="#294863" fill="none" strokeWidth="1.8"/>:
      <rect x={-a.w} y={block?-a.h:-5} width={2*a.w} height={block?2*a.h:10} fill={block?'#f2f7fb':'white'} stroke="#294863"/>}
    <text y={-a.h-12} fontWeight="700" fontSize="12">{a.ref}</text>
    <text y={a.h+14} fontSize="11">{a.value}</text>
    {a.pins.map(p=><g key={p.num} transform={'translate(0 '+p.y+')'}>
      <path d={'M'+(a.w*p.side)+' 0H'+p.x} stroke="#294863"/>
      {block&&<><text x={p.side*64} fontSize="9" textAnchor={p.side<0?'start':'end'}>{p.label}</text>
        <text x={80*p.side} y="-6" fontSize="7" fill="#596d83">{p.num}</text></>}
      {p.ncReason&&<g transform={'translate('+p.x+' 0)'} stroke="#a24d22"><title>{p.num+' · '+p.ncReason}</title>
        <path d="M-3 -3L3 3M-3 3L3 -3" strokeWidth="1.25"/></g>}
      {p.net&&<g style={{cursor:'pointer'}} onClick={()=>choose(p.net)}
        opacity={!focus||p.net===focus?1:0.27} fill={focus===p.net?'#be4810':'#007560'}>
        <title>{a.ref+'.'+p.num+' · '+p.net}</title>
        <rect x={p.x+(p.side<0?-60:0)} y="-16" width="60" height="19" fill="transparent"/>
        <path d={'M'+p.x+' 0h'+60*p.side} stroke={focus===p.net?'#d54e0a':'#07846d'} strokeWidth={focus===p.net?3:1.4}/>
        <text x={p.x+30*p.side} y="-7" fontSize="10" fontWeight="600">{p.net}</text>
      </g>}
    </g>)}
  </g>
}

export function Schematic({plan,blocked,save}:Props){
  const [output,setOutput]=useState<Result>(),[busy,B]=useState(false),[error,E]=useState('')
  const [notice,M]=useState(''),[focus,F]=useState(''),[zoom,Z]=useState(1)
  const sheet=output?.sheet
  async function run(file?:File){
    if(blocked||busy)return
    B(true);E('');M('')
    try{
      const input:{op:string,saved:object,archive?:string}={op:'schematic',saved:plan}
      if(file){
        if(file.size>1500000||!file.size)throw Error('请选择不超过 1.5 MB 的原理图工程。')
        const bytes=new Uint8Array(await file.arrayBuffer())
        let binary=''
        for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192))
        input.archive=btoa(binary)
      }
      const response=await fetch('/api/intake',{method:'POST',headers:{'Content-Type':'application/json','X-CostPilot':'s9'},body:JSON.stringify(input)})
      if(!response.ok)throw Error('本地服务未接受文件，请检查大小和启动窗口。')
      const res=await response.json()
      if(res.status!=='OK'||res.release!==false)throw Error(res.reason||'生成失败。')
      if(file){
        if(!sheet||res.checked?.digest!==plan.digest)throw Error('无法匹配当前方案。')
        M(file.name+' · '+res.checked.pins+' 个连接端点及候选封装一致。'+(sheet.sha256===res.checked.sha256?'文件字节一致。':'文件字节已变化，仅受检字段一致。'))
      }else{
        if(res.sheet?.digest!==plan.digest||res.sheet.release!==false||!res.archive)throw Error('返回的版本与当前方案不符。')
        setOutput(res)
      }
    }catch(e){E((e as Error).message)}finally{B(false)}
  }
  function download(json=false){
    if(!sheet||!output)return
    const name=json?sheet.filename+'.nets.json':sheet.filename
    save(name,json?new Blob([JSON.stringify(sheet,null,2)],{type:'application/json'}):
      new Blob([Uint8Array.from(atob(output.archive),c=>c.charCodeAt(0))],{type:'application/octet-stream'}))
    E('');M('已请求下载 '+name)
  }
  return <section className="sc-draft">
    <div className="sc-head"><div><b>嘉立创原理图 · {plan.selected}</b>
      <p>按已生效的方案生成，修改后须重新生成。已配候选封装，未经工程核准，禁止直接投板。</p></div>
      {!sheet&&<button className="cp-primary" disabled={blocked||busy} onClick={()=>run()}>生成原理图</button>}</div>
    {blocked?<p className="sc-alert">当前方案有阻断项，请在「检查结果」核对后再生成。</p>:
      !sheet&&<p>支持 ESP32-S3-WROOM-1、AHT20、I2C OLED、按键、LED、蜂鸣器和 UART / SPI 排针。5 V 支持低成本及均衡档，外部稳压 3.3 V 仅支持低成本档。</p>}
    {sheet&&<>
      <div className="sc-actions">
        <button className="cp-primary" onClick={()=>download()}>下载 .epro2</button>
        <button className="cp-outline" onClick={()=>download(true)}>下载网络清单</button>
        <label>复核本地工程<input type="file" accept=".epro2" disabled={busy} aria-label="复核本地工程"
          onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void run(f)}}/></label>
      </div>
      <p>已从生成文件读回 {sheet.parts.length} 个元件 · {Object.keys(sheet.nets).length} 条网络 · {sheet.pins} 个连接端点。另检查封装引用、焊盘与未接标记。嘉立创原生检查待执行。</p>
    </>}
    {(busy||error||notice)&&<p className={error?'sc-alert':'sc-notice'} role="status">{busy?'正在本机处理…':error||notice}</p>}
    {sheet&&<>
      <div className="sc-actions">
        <select aria-label="高亮网络" value={focus} onChange={e=>F(e.target.value)}><option value="">全部网络</option>
          {Object.keys(sheet.nets).map(n=><option key={n} value={n}>{n} · {sheet.nets[n].length} 点</option>)}</select>
        <button onClick={()=>Z(Math.max(0.5,zoom-0.25))}>缩小</button>
        <button onClick={()=>Z(1)}>{Math.round(zoom*100)}% · 复位</button>
        <button onClick={()=>Z(Math.min(3,zoom+0.25))}>放大</button>
      </div>
      <p className="sc-trace">{focus?focus+'　'+sheet.nets[focus].join('　·　'):'点击绿色网络名可高亮全部同名端点，滚动查看完整图纸。'}</p>
      <div className="sc-scroll" tabIndex={0}><svg role="img" aria-label="原理图逻辑预览" width={sheet.canvas.width*zoom} height={sheet.canvas.height*zoom}
        viewBox={'0 0 '+sheet.canvas.width+' '+sheet.canvas.height} fill="#183751" fontFamily="Consolas, monospace" dominantBaseline="middle">
        <text x={45} y={40} fontSize={15} fontWeight="700">{sheet.filename}　/　LOGIC DRAFT</text>
        {sheet.canvas.heads.map(h=><g key={h.title}><path d={'M'+h.x+' 98h310'} stroke="#b3cbcd"/>
          <text x={h.x} y={h.y} fontSize={14} fontWeight="700" fill="#087562">{h.title}</text></g>)}
        {sheet.parts.map(a=><SymbolView key={a.ref} a={a} focus={focus} choose={v=>F(v===focus?'':v)}/>)}
      </svg></div>
      <p>候选封装覆盖 {sheet.parts.length} 个元件，共 {sheet.parts.reduce((n,a)=>n+a.landCount,0)} 个焊盘。× 表示本方案未接，共 {sheet.parts.flatMap(a=>a.pins).filter(p=>p.ncReason).length} 脚。</p>
      <details><summary>展开位号、候选封装与引脚映射</summary>
        <div className="pl-scroll"><table><thead><tr><th>位号</th><th>元件</th><th>候选封装 / 焊盘数</th><th>已连接引脚</th></tr></thead>
          <tbody>{sheet.parts.map(a=><tr key={a.ref}><td>{a.ref}</td><td>{a.value}</td><td>{a.package} · {a.landCount}</td>
            <td>{a.pins.filter(p=>p.net).map(p=>p.num+' '+p.label+' → '+p.net).join('　')}</td></tr>)}</tbody></table></div></details>
      <details><summary>展开未接脚及原因</summary>
        {sheet.parts.filter(a=>a.pins.some(p=>p.ncReason)).map(a=><p key={a.ref}><b>{a.ref}　</b>
          {a.pins.filter(p=>p.ncReason).map(p=>p.num+' '+p.label).join('、')}　·　{[...new Set(a.pins.map(p=>p.ncReason).filter(Boolean))].join('、')}</p>)}</details>
      <h4>导入前请核对</h4>
      <p>封装按型号图样或通用尺寸候选。TBD、连接器、按键、蜂鸣器、电感及保护器件需落实具体料号和尺寸。未生成 PCB，不能据此下单。</p>
      {sheet.notes.map(s=><p key={s}>{s}</p>)}
      <p>在嘉立创 EDA 专业版中导入 .epro2 为独立工程，打开原理图并检查同名网络。更改请另存副本，复核不会写回工作台。</p>
    </>}
  </section>
}
