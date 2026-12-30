import {useState} from 'react'
import './pcb.css'

type Part={x:number,y:number,angle:number,ref:string,value:string,package:string,box:number[],label:number[],map:Record<string,string>}
type Track={x:number,y:number,u:number,v:number,width:number,layer:number,net:string}
type Dot={x:number,y:number,net:string}
type Pad=Dot&{ref:string,num:string,w:number,h:number,through:boolean}
export type Board={digest:string,filename:string,sha256:string,release:boolean,approvedForFabrication:boolean,
  width:number,height:number,minGap:number,length:number,antenna:number[],nativeDRC:string,unconnected:number,
  parts:Part[],pads:Pad[],tracks:Track[],vias:Dot[],nets:Record<string,string[]>,review:string[]}
type Result={board:Board,archive:string}
type Props={plan:{digest:string,selected:string},blocked:boolean,save:(n:string,b:Blob)=>void}

export function BoardDrawing({b,layer,net,pick,zoom}:{b:Board,layer:number,net:string,pick:(n:string)=>void,zoom:number}){
  const [x,y,r,d]=b.antenna
  const dim=(v:string)=>net&&v!==net ? 0.12 : 1
  return <div className="br-scroll" tabIndex={0}><svg role="img" aria-label="PCB 布局布线预览" viewBox={'-2 -2 '+(b.width+4)+' '+(b.height+4)} style={{width:zoom+'%',minWidth:480}}>
    <defs><pattern id="br-grid" width="1" height="1" patternUnits="userSpaceOnUse"><circle cx=".5" cy=".5" r=".023" fill="#b1c8bb" opacity=".35"/></pattern></defs>
    <rect width={b.width} height={b.height} fill="#11392f" stroke="#a4d5b8" strokeWidth=".09"/>
    <rect width={b.width} height={b.height} fill="url(#br-grid)"/>
    {b.antenna.length===4&&<><rect x={x} y={y} width={r-x} height={d-y} fill="#957435" fillOpacity=".32" stroke="#efcd72" strokeDasharray=".4 .3" strokeWidth=".07"/>
    <text x={(x+r)/2} y={4} fontSize=".95" textAnchor="middle" fill="#ffe197">天线净空 · 双层禁铜</text></>}
    {[2,1].map(side=><g key={side} stroke={side===1?'#ff9379':'#78b5ff'} strokeLinecap="round">
      {b.tracks.map((t,i)=>t.layer===side&&(!layer||side===layer)&&<line key={i} x1={t.x} y1={t.y} x2={t.u} y2={t.v}
        strokeWidth={t.width} opacity={dim(t.net)} onClick={()=>pick(t.net)}><title>{t.net+' · '+t.width+' mm'}</title></line>)}</g>)}
    {layer!==2&&b.parts.map(a=><rect key={a.ref} x={a.box[0]} y={a.box[1]} width={a.box[2]-a.box[0]} height={a.box[3]-a.box[1]}
      rx=".17" stroke="#cee8d9" fill="none" strokeWidth=".06" opacity=".6"/>)}
    {b.pads.map((p,i)=>(p.through||layer!==2)&&<g key={i} opacity={dim(p.net)} onClick={()=>pick(p.net)}>
      <title>{p.ref+'.'+p.num+' · '+(p.net||'未接')}</title>
      <rect x={p.x-p.w/2} y={p.y-p.h/2} width={p.w} height={p.h} fill={p.net===net&&net?'#fff1a7':p.net?'#eac373':'#819989'} rx=".055"/>
      {p.through&&(p.num==='SH'?<rect x={p.x-.6} y={p.y-.3} width="1.2" height=".6" rx=".3" fill="#0b211f"/>:<circle cx={p.x} cy={p.y} r=".5" fill="#0b211f"/>)}
    </g>)}
    {b.vias.map((v,i)=><circle key={i} cx={v.x} cy={v.y} r=".34" stroke="#ffe2a9" strokeWidth=".16" fill="#082823" opacity={dim(v.net)} onClick={()=>pick(v.net)}><title>{v.net}</title></circle>)}
    {layer!==2&&b.parts.map(a=><text key={a.ref} x={a.label[0]} y={a.label[1]} textAnchor="middle" dominantBaseline="middle"
      fill="#fff" fontWeight="600" fontSize=".84" fontFamily="monospace" opacity={net&&!Object.values(a.map).includes(net) ? 0.32 : 1}>
      {a.ref}<title>{a.value+' · '+a.package}</title></text>)}
  </svg></div>
}

export function CircuitPCB({plan,save,blocked}:Props){
  const [res,set]=useState<Result>(),[busy,B]=useState(false),[error,E]=useState(''),[msg,M]=useState('')
  const [net,N]=useState(''),[layer,L]=useState(0),[zoom,Z]=useState(100)
  const b=res?.board
  async function run(file?:File){
    if(blocked||busy)return
    B(true);E('');M('')
    try{
      const req:{op:string,saved:object,archive?:string,expected?:string}={op:'pcb',saved:plan}
      if(file){
        if(file.size>1500000||!file.size)throw Error('请选择 1.5 MB 内的原始工程。')
        const bytes=new Uint8Array(await file.arrayBuffer())
        let text=''
        for(let i=0;i<bytes.length;i+=8192)text+=String.fromCharCode(...bytes.subarray(i,i+8192))
        req.archive=btoa(text);req.expected=b?.sha256
      }
      const r=await fetch('/api/intake',{method:'POST',headers:{'Content-Type':'application/json','X-CostPilot':'s9'},body:JSON.stringify(req)})
      if(!r.ok)throw Error('本地服务不可用或方案过大。')
      const out=await r.json()
      if(out.status!=='OK'||out.release!==false)throw Error(out.reason||'未完成布线。')
      if(file){
        if(out.checked?.digest!==plan.digest||out.checked.sha256!==b?.sha256)throw Error('方案指纹不一致。')
        M(file.name+' · 文件一致，已复核 '+out.checked.pads+' 个焊盘和板上连接。')
      }else{
        if(out.board?.digest!==plan.digest||out.board.release!==false||out.board.approvedForFabrication!==false||
          out.board.unconnected!==0||!out.archive)throw Error('未通过本地校验。')
        set(out)
      }
    }catch(e){E((e as Error).message)}finally{B(false)}
  }
  function download(json=false){
    if(!res||!b)return
    const file=json?b.filename+'.pcb.json':b.filename
    save(file,json?new Blob([JSON.stringify(b,null,2)],{type:'application/json'}):
      new Blob([Uint8Array.from(atob(res.archive),c=>c.charCodeAt(0))],{type:'application/octet-stream'}))
    E('');M('已请求下载 '+file)
  }
  return <section className="br">
    <div className="pl-top"><div><h3>PCB 布局布线 · {plan.selected}</h3>
      <p>50 × 40 mm 双层温室板　·　方案 {plan.digest.slice(0,12)}　·　仅限工程评审</p></div>
      {!b&&<button className="cp-primary" disabled={blocked||busy} onClick={()=>run()}>自动布局并布线</button>}</div>
    {!b&&<p>{blocked?'请先解决方案中的阻断项。':'按当前方案同时生成可编辑原理图和 PCB。支持 5 V、左侧 USB-C、ESP32-S3-WROOM-1、AHT20、OLED 和可选蜂鸣器。提交改动后需重新生成。'}</p>}
    {b&&<div className="sc-actions"><button className="cp-primary" onClick={()=>download()}>下载 PCB 工程</button>
      <button className="cp-outline" onClick={()=>download(true)}>下载布线报告</button>
      <label>复核下载文件<input type="file" accept=".epro2" aria-label="复核 PCB 下载文件" disabled={busy}
        onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void run(f)}}/></label></div>}
    {(busy||error||msg)&&<p className={error?'sc-alert':'sc-notice'} role="status">{busy?'正在本机计算并检查连接…':error||msg}</p>}
    {b&&<>
      <div className="br-stats">{[['元件',b.parts.length],['焊盘',b.pads.length],['网络',Object.keys(b.nets).length],['过孔',b.vias.length],['本地未连',b.unconnected],['最小异网间距',b.minGap+' mm']].map(([k,v])=><div key={k}><small>{k}</small><b>{v}</b></div>)}</div>
      <div className="sc-actions">{['双层','顶层','底层'].map((s,i)=><button key={i} aria-pressed={layer===i} onClick={()=>L(i)}>{s}</button>)}
        <select aria-label="PCB 高亮网络" value={net} onChange={e=>N(e.target.value)}><option value="">全部网络</option>{Object.keys(b.nets).map(n=><option key={n}>{n}</option>)}</select>
        <button onClick={()=>Z(Math.max(100,zoom-50))}>缩小</button><button onClick={()=>Z(100)}>{zoom}%</button><button onClick={()=>Z(Math.min(350,zoom+50))}>放大</button></div>
      <BoardDrawing b={b} layer={layer} zoom={zoom} net={net} pick={n=>N(n===net?'':n)}/>
      <p className="br-key"><span>顶层</span><span>底层</span>焊盘为金色，未接脚为灰色。底层按顶视方向显示。</p>
      <p className="sc-trace">{net?net+'　'+b.nets[net].join('　·　'):b.tracks.length+' 段走线　·　总长 '+b.length+' mm　·　点击焊盘或走线查看端点'}</p>
      <h4>嘉立创原生 DRC 未执行</h4>{b.review.map(note=><p key={note}>{note}</p>)}
      <details><summary>查看坐标与候选封装</summary><p>以板框左上角为原点，向右、向下为正。单位 mm。</p>
        <div className="pl-scroll"><table><thead><tr><th>位号</th><th>元件</th><th>候选封装</th><th>X / Y</th><th>旋转</th></tr></thead>
          <tbody>{b.parts.map(a=><tr key={a.ref}><td>{a.ref}</td><td>{a.value}</td><td>{a.package}</td><td>{a.x} / {a.y}</td><td>{a.angle}°</td></tr>)}</tbody></table></div></details>
    </>}
  </section>
}
