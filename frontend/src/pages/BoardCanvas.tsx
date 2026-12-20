import type {Row} from './ValidationReport'
import type {Board} from '../pcb/model'
import {box} from '../pcb/model'
export function Circuit({row,focus,pick}:{row:{board:Board}&Pick<Row,'positions'|'labels'|'pads'|'traces'|'vias'|'pinMap'>;focus:string;pick:(s:string)=>void}){
 const {board:b,positions,labels}=row,{width:w,height:h}=b
 const nets=[...new Set(Object.values(row.pinMap))]
 function color(net:string){return net==='GND'?'#7ce0bd':net==='VCC'||net==='5V'?'#ffad66':'hsl('+((214+nets.indexOf(net)*137)%360)+' 89% 74%)'}
 const opacity=(n:string)=>focus&&n!==focus?.13:1
 return <div className="cp456-board"><svg className="cp456-svg" viewBox={[-1.3,-1.1,w+2.6,h+2.6].join(' ')} aria-label="布线路径">
 <defs><pattern id="grid7" width="1" height="1" patternUnits="userSpaceOnUse"><circle cx=".5" cy=".5" r=".03" fill="#80c8c5" opacity=".46"/></pattern></defs>
 <rect width={w} height={h} fill="#0e4142" stroke="#99cdba" strokeWidth=".05"/><rect width={w} height={h} fill="url(#grid7)"/>
 {b.parts.map(p=>{const r=box(p,positions[p.ref]);return <rect key={p.ref} x={r.x-r.w/2+.25} y={h-r.y-r.h/2+.25} width={r.w-.5} height={r.h-.5} fill={('dnp' in p && p.dnp)?'none':'#0a3035'} strokeDasharray={('dnp' in p && p.dnp)?'.3 .2':undefined} stroke={p.ref==='TVS1'?'#ffb250':'#75aba5'} strokeWidth=".04"/>})}
 {row.traces.map((t,i)=><polyline key={i} points={t.points.map(([x,y])=>x+','+(h-y)).join(' ')} fill="none" stroke={color(t.net)} strokeWidth={t.width} strokeLinejoin="round" strokeDasharray={t.layer?'.25 .16':undefined} opacity={opacity(t.net)}/>)}
 {row.vias.map((v,i)=><circle key={i} cx={v.at[0]} cy={h-v.at[1]} r=".345" stroke={color(v.net)} strokeWidth=".17" fill="#0a1924" opacity={opacity(v.net)}/>)}
 {Object.entries(row.pads).map(([id,{net,rect:r}])=><g key={id} opacity={opacity(net)} onClick={()=>pick(net)} style={{cursor:'pointer'}}>
 <title>{id+' · '+net}</title><rect x={r.x1} y={h-r.y2} width={r.x2-r.x1} height={r.y2-r.y1} fill="#ffda92" stroke={color(net)} strokeWidth=".06"/>
 <text x={(r.x1+r.x2)/2} y={h-(r.y1+r.y2)/2+.125} fontSize=".36" textAnchor="middle" fill="#182d3a">{id.split('.')[1]}</text></g>)}
 {Object.entries(labels).map(([k,[x,y]])=><text key={k} x={x} y={h-y+.24} fill="white" fontSize=".69" fontWeight="600" textAnchor="middle" paintOrder="stroke" stroke="#0b3437" strokeWidth=".11">{k}</text>)}
 <text x={w/2} y={h+.96} textAnchor="middle" fontSize=".52" fill="#8bafbc">{w} × {h} mm</text>
 </svg><div className="cp456-nets">{['',...nets].map(n=><button key={n} aria-pressed={n===focus} onClick={()=>pick(n)}>{n&&<i style={{background:color(n)}}/>}{n||'全部'}</button>)}</div></div>
}

