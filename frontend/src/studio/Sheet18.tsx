import type {Probe} from './Canvas75'
import {useState} from 'react'
export type Drawing={wireNets?:Record<string,string>,terminals?:[string,string,number,number,string][],frame?:{rects:number[][],legacy:boolean,revision?:string,caption?:string},paths:[string,string][],labels:[string,number,number,string,number,'start'|'middle'|'end'][]}
export function Diagram({d,viewport,focus,probe}:{probe?:Probe,d:Drawing,viewport?:string,focus?:string}){
 return <svg xmlns="http://www.w3.org/2000/svg" viewBox={viewport??(d.frame&&!d.frame.legacy?"24 24 1122 780":"36 36 1590 1110")} width="100%" role="img" aria-label="原理图坐标回读">
  {d.frame?<g>
  {d.frame.rects.map(([x,y,w,h],i)=><rect key={i} x={x} y={y} width={w} height={h} fill="none" stroke="#bc674c"/>)}
  <text x="716" y="702" fontSize="14" fill="#756b59">COSTPILOT　 /　 A4　 /　 {d.frame.legacy?'S30 · 旧版越界':d.frame.revision||'S30 R1'}</text>
  <text x="716" y="734" fontSize="11" fill="#756b59">{d.frame.caption||'RC FILTER BANK'}　 /　 COORDINATE PREVIEW</text></g>:<>
  <rect x="48"  y="48" width="1558" height="1074" fill="#fffdf7" stroke="#b8aea2"/>
  <rect x="1181" y="996" width="425" height="126" fill="#f5f3e9" stroke="#b8aea2"/>
  <text x="1200" y="1070" fontSize="13" fill="#756b59">COSTPILOT　 /　 COORDINATE PREVIEW</text></>}
  {d.paths.map(([k,p],i)=>{
   const net=probe&&d.wireNets?.[i],hit=net&&net===probe?.net
   return <polyline key={i} points={p} stroke={hit?'#0067d5':k==='wire'?'#198351':'#b53222'}
    fill="none" strokeWidth={hit?2.8:1} opacity={net&&probe?.net&&!hit ? .32 : 1}
    data-net={net||undefined} onClick={net?()=>probe?.pick(net):undefined}/>
  })}
  {probe&&d.terminals?.map(([id,net,x,y])=>{
   const exact=id===probe.pin
   if(!exact&&net!==probe.net&&(!probe.refId||probe.net||!id.startsWith(probe.refId+'.')))return null
   return <circle key={id} data-pin={id} cx={x} cy={y} r={exact?5:3.5} fill={exact?'#ffc34e':'#fff'}
    stroke="#0062b9" strokeWidth="2" onClick={()=>probe.pick(net,id.split('.')[0],id)}><title>{id+' · '+net}</title></circle>
  })}
  {focus&&d.labels.map(([kind,x,y,value],i)=>kind==="Designator"&&value===focus&&<rect key={"focus"+i} x={x-23} y={y-10} width={46} height={20} rx={4} fill="#ffde79" stroke="#a1650b"/>)}
  {d.labels.map(([k,x,y,text,size,align],i)=>{
   const net=k==='NET',ref=k==='Designator'
   const selected=probe&&((net&&probe.net===text)||(ref&&probe.refId===text))
   return <text key={'t'+i} x={x} y={y} textAnchor={align} dominantBaseline="central"
   data-net={probe&&net?text:undefined} data-ref={probe&&ref?text:undefined}
   onClick={probe&&(net||ref)?()=>net?probe.pick(text):probe.pick('',text):undefined}
   stroke={selected?'#ffeb9f':undefined} strokeWidth={selected?4:undefined} paintOrder="stroke"
   fontSize={size} fontFamily="Arial, sans-serif" fontWeight={k==='Designator'||k==='text'?700:400}
   fill={selected?'#003676':k==='NET'?'#005acf':k==='Designator'?'#1720a3':'#263a49'}>{text}</text>
  })}
 </svg>
}

export function Sheet({d}:{d:Drawing}){
 const [zoom,set]=useState(false)
 return <div>
  <button type="button" onClick={()=>set(!zoom)}>{zoom?'查看全页':'放大原理图'}</button>
  <div className="ac-viewport"><div className={zoom?'ac-large':''}><Diagram d={d}/></div></div>
  <p>按工程坐标回读，字体及图框为示意。放大后可滚动查看。</p>
 </div>
}
