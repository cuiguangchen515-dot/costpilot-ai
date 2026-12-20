import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import './schematic.css'
import {ErcPanel} from './ErcPanel'
import type {Location} from './erc'
import {TelCheck} from './TelCheck'
import {Connections, type Composition} from './Connections'
import {calculate, toCsv, yuan, type Item, type Prices, type Summary, type Screening, type Rules} from './quote'

type Point = [number,number]
type Part = {ref:string; x:number; y:number; mpn:string; supplier:string; value:string; body:number[]; rotation:number; pins:Record<string,string>}
type Page = {profile:string; frame?:{yUp:boolean; titleX:number;titleY:number;minimum:number;titleClearance:number}; lines:{path:Point[];net:string}[]; ports:{net:string;point:Point;kind:string;rotation:number}[];
  parts:Part[]; pins:Record<string,Point>; nets:Record<string,string>; junctions:Record<string,Point[]>;
  checks:{matched:number;segments:number;foreign_contacts:number}}
type Book = {requests:string[];compact:boolean;pages:Page[];project:{id:string;changes:unknown[];metadata:Summary & {composition:Composition}}}
declare global {interface Window {s31?:Book[];s36?:Record<string,Composition>}}
const palette:Record<string,string>={GND:'#5e7187',VIN:'#bc520b',VOUT:'#007858','5V':'#bc520b',N_OUT:'#0b6f93',N_LED:'#007858',N_CTRL:'#9c4577',N_TRIG:'#754cb0',N_DIS:'#2364ca'}
const color=(n:string)=>palette[n]||'#3265c4'
function save(filename:string,body:string,type:string) {
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([body],{type}));a.download=filename;a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1500)
}
function SymbolShape({p}:{p:Part}) {
  const [a,b,c,d]=p.body
  const up=p.rotation!==0
  const label=p.ref+'  '+(p.ref.startsWith('U')?p.mpn:p.value+(p.ref.startsWith('R')?'Ω':''))
  const desc=up ? [p.x+19,p.y+3] : [p.x+(p.ref.startsWith('R')?4:0),b-10]
  return <g stroke="#193652" strokeWidth="1.6" fill="#fff">
    <title>{p.ref+' · '+p.mpn+' · '+p.supplier}</title>
    {p.ref.startsWith('C') ? <g transform={`translate(${p.x} ${p.y}) rotate(${up?90:0})`}>
      <path d={`M -${up?(d-b)/2:(c-a)/2} 0 H -3 M 3 0 H ${up?(d-b)/2:(c-a)/2} M-3 -9V9 M3 -9V9`} fill="none" strokeWidth="2.2"/>
    </g> : p.ref.startsWith('LED') ? <g transform={`translate(${p.x} ${p.y})`}><path d="M-12 0H-8 M-8 -8V8 M-8 0L8 -8V8Z M8 0H12 M0 -10l7 -7m-4 0h4v4 M8 -10l7 -7m-4 0h4v4"/></g> :
      <rect x={a} y={b} width={c-a} height={d-b} rx={p.ref.startsWith('U')?3:0} fill="#f2f7fb"/>}
    <text x={desc[0]} y={p.ref.startsWith('U')?b-11:p.ref.startsWith('LED')?b-20:desc[1]} textAnchor={up?'start':'middle'} fill="#122c45" stroke="none" fontWeight="600" fontSize="11">{label}</text>
  </g>
}
// Keep the editor coordinates in JSON. Project only for SVG display.
function screen(p:Page):Page {
  if(!p.frame?.yUp)return p
  const point=([x,y]:Point):Point=>[x,825-y]
  return {...p, pins:Object.fromEntries(Object.entries(p.pins).map(([id,v])=>[id,point(v)])),
    parts:p.parts.map(v=>({...v,y:825-v.y,body:[v.body[0],825-v.body[3],v.body[2],825-v.body[1]]})),
    ports:p.ports.map(v=>({...v,point:point(v.point)})),
    lines:p.lines.map(v=>({...v,path:v.path.map(point)})),
    junctions:Object.fromEntries(Object.entries(p.junctions).map(([n,v])=>[n,v.map(point)]))}
}

export function Drawing({page:source,net,select,full=false,mark}:{page:Page;mark?:string;net:string;select:(n:string)=>void;full?:boolean}){
  const page=screen(source)
  const frame=full&&page.frame
  const icPins: Record<string,string[]> = {
    '3V3':['GND','VOUT','VIN','VOUT'],
    '1V8':['GND','OUT','IN','OUT'],
    '555':['GND','TRIG','OUT','RESET','CONT','THRES','DISCH','VCC']
  }
  const fade=(n:string)=>!net||n===net?1:0.13
  const points=[...Object.values(page.pins),...page.ports.map(q=>q.point),...page.lines.flatMap(l=>l.path)]
  const xs=points.map(a=>a[0]),ys=points.map(a=>a[1])
  const x0=Math.min(...xs)-70,y0=Math.min(...ys)-52
  return <svg id="s31-drawing" role="img" aria-label={page.profile+' 原理图'} xmlns="http://www.w3.org/2000/svg" fontFamily="Arial,sans-serif"
    viewBox={frame?"0 0 1170 825":`${x0} ${y0} ${Math.max(...xs)-x0+93} ${Math.max(...ys)-y0+52}`}>
    <rect x="0" y="0" width="1200" height="850" fill="white" onClick={()=>select('')}/>
    {frame&&<g pointerEvents="none">
      <rect x={12} y={12} width={1146} height={801} fill="none" stroke="#879bad"/>
      <rect x={frame.titleX} y={825-frame.titleY} width={1158-frame.titleX} height={frame.titleY-12} fill="#f1f5f9" stroke="#879bad"/>
      <path d={`M${frame.titleX-frame.minimum} 813 V${825-frame.titleY-frame.minimum} H1158`} strokeDasharray="6 4" stroke="#b77918" fill="none"/>
      <text x={frame.titleX+25} y={670} fontSize="16" fill="#46637c">标题栏预留区 · A4 示意</text>
      <text x={frame.titleX+25} y={701} fontSize="13" fill="#64748b">虚线为排版留白边界</text>
      <text x={frame.titleX+25} y={779} fontWeight="bold" fontSize="21" fill="#173650">CostPilot　/　{page.profile}</text>
    </g>}
    {page.lines.map((l,i)=><g key={i} onClick={()=>select(l.net)} opacity={fade(l.net)} style={{cursor:'pointer'}}>
      <title>{l.net}</title>
      {[9,net===l.net?2.5:1.6].map((w,j)=><polyline key={j} points={l.path.map(p=>p.join(',')).join(' ')} fill="none" strokeLinecap="round" strokeLinejoin="round" strokeWidth={w} stroke={color(l.net)} strokeOpacity={j?1:0}/>)}
    </g>)}
    {Object.entries(page.junctions).flatMap(([n,v])=>v.map(([x,y])=><circle key={n+x+y} cx={x} cy={y} r={3} fill={color(n)} opacity={fade(n)}/>))}
    {page.parts.map(t=><g key={t.ref}>
      <SymbolShape p={t}/>
      {Object.entries(t.pins).map(([id,n])=>{
        const [x,y]=page.pins[t.ref+'.'+id], [l,b,r,u]=t.body
        const X=Math.max(l,Math.min(r,x)),Y=Math.max(b,Math.min(u,y))
        return <g key={id} opacity={fade(n)} onClick={()=>select(n)} style={{cursor:'pointer'}}>
          <title>{t.ref+'.'+id+' · '+n}</title>
          <line x1={x} y1={y} x2={X} y2={Y} stroke="#193652" strokeWidth="1.5"/>
          {mark===t.ref+'.'+id&&<circle data-marker="erc" cx={x} cy={y} r="7" fill="none" stroke="#d54413" strokeWidth="2"/>}
          <circle cx={x} cy={y} r="2.15" fill={color(n)}/>
          {t.ref.startsWith('U')&&<text x={X+Math.sign(X-x)*3} y={Y+(Y>y?9:Y<y?-4:2.6)}
            textAnchor={X>x?'start':X<x?'end':'middle'} fontSize="7.1" fill={color(n)}>
            {X<x?icPins[page.profile][+id-1]+' '+id:id+' '+icPins[page.profile][+id-1]}</text>}
        </g>
      })}
    </g>)}
    {page.ports.map((p,i)=>{
      const [x,y]=p.point,dir=p.rotation===180?-1:1
      return <g key={i} onClick={()=>select(p.net)} style={{cursor:'pointer'}} opacity={fade(p.net)} stroke={color(p.net)} strokeWidth="1.6" fill="none" transform={`translate(${x} ${y})`}>
        {p.kind==='Ground'? <><path d="M-7 0H7 M-5 4H5 M-2 8H2" transform={`scale(1,${dir})`}/>
          <text x={0} y={dir===1?19:-13} fontSize="8" stroke="none" fill={color(p.net)} textAnchor="middle">GND</text></>:
         <text x={p.kind==='BI'?dir*4:0} y={p.kind==='BI'?3:dir===1?-4:12} textAnchor={p.kind==='BI'?(dir===1?'start':'end'):'middle'} fontSize="9" fontWeight="bold" stroke="none" fill={color(p.net)}>{p.net}</text>}
      </g>
    })}
    {page.profile==='555'&&page.lines.filter(l=>['N_CTRL','N_DIS','N_OUT','N_LED'].includes(l.net)).map(l=>{
      const n=l.net
      const [x,y]=n==='N_LED'?l.path[2]:l.path[0]
      const [dx,dy]=n==='N_DIS'?[73,-5]:n==='N_CTRL'?[41,12]:n==='N_OUT'?[-72,12]:[43,-5]
      return <text key={n} x={x+dx} y={y+dy} fontSize="8.5" textAnchor="middle" fill={color(n)}
        opacity={fade(n)} onClick={()=>select(n)} style={{cursor:'pointer'}}>{n}</text>
    })}
    {page.profile!=='555'&&['VIN','VOUT'].map((n,i)=>{
      const [x,y]=page.pins[i?(page.profile==='1V8'?'U1.2':'U1.4'):'U1.3']
      return <text key={n} x={x+(i?53:-53)} y={y+(i?-7:14)} onClick={()=>select(n)} style={{cursor:"pointer"}} fontSize="11" fill={color(n)} textAnchor="middle" fontWeight="bold" opacity={fade(n)}>{n}</text>
    })}
  </svg>
}
function ScreeningList({info,total}:{info:Screening;total:number}){
  const options=info.matched.flatMap(r=>r.candidates.map(c=>({base:r,option:c})))
  return <details className="s35-screen" open={options.length>0}>
    <summary>同型号替代初筛　·　{options.length} 个候选　·　原 BOM 保持不变</summary>
    <p>本地器件库快照 {info.capturedAt.slice(0,10)}，覆盖 {info.matched.length}/{total} 种料号。未覆盖的料号无法判定。候选不计入报价。</p>
    {options.map(({base,option:c})=><div key={base.supplier+'-'+c.supplier}>
      <b>{base.supplier} （{base.category}） → {c.supplier} （{c.category}）</b>
      <strong>　{c.status==='BLOCKED'?'暂不可替换':'待人工复核'}</strong>
      <p>{c.reasons.join('、')||'几何初筛一致，仍需核对电气参数及实际工况。'}</p>
    </div>)}
  </details>
}

function Budget({items,info}:{items:Item[];info:Screening}){
  const [rules,setRules]=useState<Rules>({})
  const [advanced,expand]=useState(false)
  const [prices,update]=useState<Prices>({})
  const [count,setCount]=useState('1')
  const [onlyMissing,filter]=useState(false)
  const [editing,focus]=useState('')
  let data:ReturnType<typeof calculate>|undefined,problem=''
  try{data=calculate(items,prices,count,rules)}catch(e){problem=(e as Error).message}
  const result=data
  const rows=items.map((item,i)=>({item,row:result?.rows[i]}))
    .filter(({item,row})=>!onlyMissing||!row||row.cost===null||item.supplier===editing)
  return <section className="s34">
    <div className="s34-bar">
      <label>整套数量　<input aria-label="整套数量" inputMode="numeric" value={count} onChange={e=>setCount(e.target.value)}/></label>
      <button aria-pressed={advanced} onClick={()=>expand(!advanced)}>{advanced?'收起采购条件':'起订量与包装'}</button>
      <button aria-pressed={onlyMissing} onClick={()=>filter(!onlyMissing)}>只看缺价</button>
      <button disabled={!result} onClick={()=>result&&save('CostPilot-BOM-'+count+'.csv',toCsv(result),'text/csv;charset=utf-8')}>导出全部 CSV</button>
    </div>
    {problem&&<p role="alert">{problem}</p>}
    {result&&<div className="s34-totals">
      <div>批量用料<strong>{result.qty} 件 · {items.length} 种</strong></div>
      <div>{result.missing?'已报价小计':'元件总价'}<strong>{result.missing===items.length?'待报价':'¥ '+yuan(result.known)}</strong></div>
      <div>缺价料号<strong>{result.missing} 种</strong></div>
      <div>双报价行比全选 A 节省<strong>{result.paired?'¥ '+yuan(result.saved):'待比价'}</strong></div>
    </div>}
    <p>每套含全部图页各一份。同一料号按 A、B 两份报价的采购总额择低，同额取余量较少者。空白单价表示未知。已报价行多购 {result?.extra??'—'} 件。</p>
    <p>按起订量和需求量中较大者向上取整到包装倍数，每行加一次固定费。默认 1 件起订、1 件一包、固定费 0 元。收起仍生效。请填对应批量的人民币单价，未计跨行运费。刷新或更换需求前请导出 CSV。</p>
    <ScreeningList info={info} total={items.length}/>
    <div className="s34-scroll"><table><thead><tr>
      {['料号 / 型号','单套位号','批量数量','单价 A','单价 B','选用','实购 / 余量','金额 / 元'].map(t=><th key={t}>{t}</th>)}
    </tr></thead><tbody>
    {rows.map(({item:r,row})=><tr key={r.supplier} onFocus={()=>focus(r.supplier)} onBlur={event=>{
        if(!event.currentTarget.contains(event.relatedTarget))focus('')
      }}>
      <td><b>{r.supplier}</b>　{r.value}<br/>{r.mpn}</td><td>{r.refs.join(' · ')}</td><td>{row?.quantity??'—'}</td>
      {([0,1] as const).map(i=><td key={i}><input inputMode="decimal" aria-label={r.supplier+' 单价 '+(i?'B':'A')} placeholder="未填"
        value={prices[r.supplier]?.[i]??''} onChange={e=>{
          const pair:[string,string]=[...(prices[r.supplier]??['',''])]
          pair[i]=e.target.value
          update({...prices,[r.supplier]:pair})
        }}/>
        {advanced&&<div className="s35-terms">
          {(['min','pack','fee'] as const).map((field,j)=>{
            const key=i?'B':'A'
            const label=['起订量','包装倍数','固定费'][j]
            return <label key={field}>{label}<input aria-label={r.supplier+' '+key+' '+label}
              inputMode={j===2?'decimal':'numeric'} placeholder={j===2?'0':'1'}
              value={rules[r.supplier]?.[key]?.[field]??''}
              onChange={e=>{
                const value=e.target.value
                setRules(old=>({...old,[r.supplier]:{...old[r.supplier],[key]:{...old[r.supplier]?.[key],[field]:value}}}))
              }}/></label>
          })}
          <b>合计 {yuan((i?row?.B:row?.A)?.total??null)||'—'}</b>
        </div>}</td>)}
      <td>{row?.source??'—'}</td><td>{row?.buy!=null?row.buy+' / '+(row.buy-row.quantity):'—'}</td><td>{yuan(row?.cost??null)||'—'}</td>
    </tr>)}</tbody></table></div>
    {!rows.length&&<p>所有料号都已有报价。</p>}
  </section>
}

function Compare({summary,page,compact}:{summary:Summary;page:number;compact:boolean}){
  const scores=summary.layoutComparison[page]
  return <details className="s34">
    <summary>比较两种排版　·　当前线长 {compact?scores.compact.wireLength:scores.wide.wireLength}　·　最小器件间距 {compact?scores.compact.minPartGap:scores.wide.minPartGap}</summary>
    <div className="s34-scroll"><table><thead><tr>{['本页方案','导线总长','路径内转弯','最小器件间距','标题栏留白','相对线长分'].map(t=><th key={t}>{t}</th>)}</tr></thead>
      <tbody>{[scores.compact,scores.wide].map((r,i)=><tr key={i}><td>{i?'宽松':'紧凑'}{compact===(i===0)?' · 当前':''}</td>
        <td>{r.wireLength}</td><td>{r.pathTurns}</td><td>{r.minPartGap}</td><td>{r.titleClearance}</td><td>{r.lengthScore}</td></tr>)}</tbody>
    </table></div>
    <p>长度按原理图坐标计算。线长分取较短方案长度除以本方案长度，再乘 100。间距按含引脚的器件边界估算。分数只衡量线长，无法判断文字可读性或电气性能。</p>
  </details>
}

export function SchematicView(){
  const [tab,setTab]=useState<'drawing'|'connections'|'budget'|'audit'|'erc'>('drawing')
  const offline=window.s31
  const [book,setBook]=useState<Book|undefined>(offline?.[0]),[history,setHistory]=useState<Book[]>([])
  const [page,setPage]=useState(0),[net,setNet]=useState(''),[text,setText]=useState('')
  const [error,setError]=useState(''),[busy,setBusy]=useState(false),[zoom,setZoom]=useState(1)
  const [full,setFull]=useState(false)
  const [focusPin,mark]=useState<(Location&{origin:string})|undefined>()
  const board=useRef<HTMLDivElement>(null)
  useLayoutEffect(()=>{
    if(tab!=='drawing'){
      if(focusPin)mark(undefined)
      return
    }
    const area=board.current
    const canvas=area?.firstElementChild as HTMLDivElement | null
    const box=canvas?.querySelector('svg')?.viewBox.baseVal
    if(!area||!canvas||!box||!box.height)return
    // Fit the drawing to the viewport before applying zoom, including the phone minimum.
    canvas.style.width='calc(max(540px, min(100%, '+(67*box.width/box.height)+'vh)) * '+zoom+')'
    if(!focusPin){
      if(zoom===1){area.scrollLeft=0;area.scrollTop=0}
      return
    }
    const target=canvas.querySelector('[data-marker="erc"]')
    const reveal=()=>target?.scrollIntoView({block:'center',inline:'center'})
    reveal()
    window.addEventListener('resize',reveal)
    return ()=>window.removeEventListener('resize',reveal)
  },[book,page,tab,focusPin,zoom,full])
  function clearMark(){mark(undefined)}
  function exportSvg(){
    const svg=document.getElementById('s31-drawing')!.cloneNode(true) as SVGElement
    svg.querySelectorAll('[data-marker]').forEach(el=>el.remove())
    svg.querySelectorAll('[opacity]').forEach(el=>el.setAttribute('opacity','1'))
    save('P'+(page+1)+'-'+p!.profile+'.svg',svg.outerHTML,'image/svg+xml')
  }
  const ticket=useRef(0)
  async function build(lines:string[],old?:Book,selection?:number[]){
    const shared=selection??old?.project.metadata.composition.sharedPages??[]
    const optimize=!!old&&selection===undefined
    const k=++ticket.current
    setError('');setBusy(true)
    try{
      let result:Book
      if(offline){
        const base=optimize?offline[old?.compact?1:0]:old??offline[0]
        const composition=window.s36?.[shared.join(',')]
        if(!composition)throw Error('该组合未预编译，原方案已保留')
        result={...base,project:{...base.project,metadata:{...base.project.metadata,composition}}}
      }
      else {
        const res=await fetch('/api/schematic/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({requests:lines,compact:old?.compact??true,optimize,shared_pages:shared})})
        const data=await res.json()
        if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:'请检查输入，每次限 1 至 8 个样例。')
        result=data
      }
      if(k!==ticket.current)return
      if(!result.project.metadata.composition)throw Error('请确认后端已更新到 S3.6')
      if(old&&result.project.id!==old.project.id)throw Error('图页标识已变化，请重新生成')
      if(optimize&&old&&result.project.metadata.composition.id!==old.project.metadata.composition.id)
        throw Error('排版改变了模块连接，已保留原方案')
      if(selection&&old)result.project.changes=old.project.changes
      clearMark();setHistory(old?[...history.slice(-8),old]:[]);setBook(result)
      if(!old){setPage(0);setNet('');setZoom(1)}
    }catch(e){if(k===ticket.current)setError(String(e))}
    finally{if(k===ticket.current)setBusy(false)}
  }
  useEffect(()=>{
    if(offline)return
    let alive=true
    fetch('/api/schematic/examples').then(r=>r.json()).then(v=>{if(alive){const lines=Object.values(v) as string[];setText(lines.join('\n'));void build(lines)}}).catch(()=>{if(alive)setError('请检查后端连接')})
    return ()=>{alive=false;ticket.current++}
  },[])
  const p=book?.pages[page]
  const links=book?.project.metadata.composition.nets.find(g=>g.shared&&g.endpoints.some(e=>e.page===page+1&&e.local===net))
  const select=(n:string)=>{clearMark();setNet(n===net?'':n)}
  return <section className="s31">
    <header><div><small>COSTPILOT　/　S3.8 · ENET1</small><h1>原理图工作台</h1></div><span>离线方案 · 实机待验</span></header>
    {!offline&&<details><summary>输入需求 · 每行一个模块，初始各页独立</summary><textarea aria-label="模块需求" value={text} onChange={e=>setText(e.target.value)} rows={4}/><button disabled={busy} onClick={()=>build(text.split('\n').filter(x=>x.trim()))}>生成方案</button></details>}
    {error&&<p role="alert">{error}　{book?'下方保留前一次结果。':''}</p>}
    {book&&p&&<>
      <div className="s34-bar">
        <button aria-pressed={tab==='drawing'} onClick={()=>setTab('drawing')}>图纸与排版</button>
        <button aria-pressed={tab==='connections'} onClick={()=>setTab('connections')}>模块连接</button>
        <button aria-pressed={tab==='erc'} onClick={()=>setTab('erc')}>电气检查</button>
        <button aria-pressed={tab==='audit'} onClick={()=>setTab('audit')}>网表核验</button>
        <button aria-pressed={tab==='budget'} onClick={()=>setTab('budget')}>整套 BOM · {book.project.metadata.bom.length} 种料号</button>
      <button disabled={!history.length||busy} onClick={()=>{clearMark();setBook(history[history.length-1]);setHistory(history.slice(0,-1))}}>撤销</button>
      </div>
      <div hidden={tab!=='connections'}>
        <Connections key={book.project.metadata.composition.id} model={book.project.metadata.composition}
          locate={(n,local)=>{clearMark();setPage(n-1);setNet(local);setZoom(1);setTab('drawing')}}
          busy={busy} apply={selection=>build(book.requests,book,selection)} save={save}/>
      </div>
      <div hidden={tab!=='erc'}>
        <ErcPanel key={book.project.id} pages={book.pages} projectId={book.project.id} composition={book.project.metadata.composition}
          save={save} locate={(x,origin)=>{setPage(x.page-1);setNet(x.local);setZoom(1);setFull(false);mark({...x,origin});setTab('drawing')}}/>
      </div>
      <div hidden={tab!=='audit'}>
        <TelCheck key={book.project.id} pages={book.pages} projectId={book.project.id} save={save}
          locate={(n,local)=>{clearMark();setPage(n-1);setNet(local);setZoom(1);setTab('drawing')}}/>
      </div>
      <div hidden={tab!=='budget'}><Budget key={book.project.id} items={book.project.metadata.bom} info={book.project.metadata.screening}/></div>
      <div hidden={tab!=='drawing'}>
      <nav>{book.pages.map((q,i)=><button key={i} aria-pressed={i===page} onClick={()=>{clearMark();setPage(i);setNet('');setZoom(1)}}>P{i+1}　{q.profile==='555'?'555 闪烁 LED':q.profile==='3V3'?'3.3 V 稳压':'1.8 V 稳压'}</button>)}</nav>
      <Compare summary={book.project.metadata} page={page} compact={book.compact}/>
      <div className="s31-ops"><strong>{p.parts.length} 件　·　{p.checks.matched} 脚　·　{p.checks.segments} 线段</strong>
      {p.frame&&<button aria-pressed={full} onClick={()=>{setFull(!full);setZoom(1)}}>{full?'聚焦电路':'查看 A4 图框'}</button>}
      <button onClick={()=>setZoom(Math.max(1,zoom-0.25))}>−</button><button onClick={()=>setZoom(1)}>{Math.round(zoom*100)}%</button><button onClick={()=>setZoom(Math.min(3,zoom+0.25))}>＋</button>
      <button disabled={busy} onClick={()=>build(book.requests,book)}>{book.compact?'增大间距':'紧凑排版'}</button>
      </div>
      {focusPin&&<div className="s34-bar s38-jump"><strong>{focusPin.origin} · 方案位置 P{focusPin.page}.{focusPin.pin}　{focusPin.local}</strong>
        <button onClick={()=>{clearMark();setNet('');setTab('erc')}}>返回电气检查</button></div>}
      <div className="s31-board" ref={board} tabIndex={0} aria-label="原理图，可在图内滚动"><div style={{margin:'0 auto'}}><Drawing mark={focusPin?.pin} full={full} page={p} net={net} select={select}/></div></div>
      <p className="s31-pan">图纸超出窗口时，可在图内滚动或滑动。点击百分比重置缩放。</p>
      <div className="s31-nets"><button onClick={()=>{clearMark();setNet('')}} aria-pressed={!net}>全部网络</button>{[...new Set(Object.values(p.nets))].map(n=><button key={n} aria-pressed={net===n} style={{color:color(n)}} onClick={()=>select(n)}>●　{n}</button>)}</div>
      <p>{net?net+'　'+Object.keys(p.nets).filter(k=>p.nets[k]===net).join('　·　'):book.project.metadata.composition.sharedPages.includes(page+1)?'本页共用外部 5 V 和地线。选择输入或地线查看其他图页。':'本页独立供电。点击连线或网络名可高亮对应引脚。'}</p>
      {links&&<div className="s34-bar"><strong>{links.name} 跨页连接</strong>{links.endpoints.map(e=><button key={e.netId}
        aria-pressed={page+1===e.page} onClick={()=>{clearMark();setPage(e.page-1);setNet(e.local);setZoom(1)}}>P{e.page}.{e.local}</button>)}</div>}
      <footer><span>{p.frame?'标题栏预留 '+p.frame.titleClearance+' 坐标单位 · 实机待验':'几何检查通过 · 实机待验'}</span>
      <button onClick={exportSvg}>导出图纸 SVG</button>
      <button onClick={()=>save('S38-project.json',JSON.stringify(book.project,null,2),'application/json')}>下载方案 JSON</button></footer></div>
    </>}
  </section>
}
