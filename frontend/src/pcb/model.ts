// Millimetres, origin at lower left, positive angles counter-clockwise.
export type XY={x:number;y:number}
export type Pose=XY & {angle:number}
export type Rect=XY & {w:number;h:number}
export type Pad=Rect & {id:string;net:string;oval:boolean}
export type Part={ref:string;mpn:string;supplier:string;footprint:string;group:string;
  w:number;h:number;pads:Pad[];pose:Pose;locked:boolean;edge?:string}
export type Board={name:string;width:number;height:number;source:string;hashes:string[];parts:Part[];
  links:string[][];keepouts:Rect[]}
export type Layout=Record<string,Pose>
export const margin=.5, halo=.25
export const round=(v:number)=>Math.round(v*1000000)/1000000
export function initial(b:Board):Layout{return Object.fromEntries(b.parts.map(p=>[p.ref,{...p.pose}]))}
export function box(p:Part,t:Pose):Rect{
  return {x:t.x,y:t.y,w:(t.angle%180?p.h:p.w)+2*halo,h:(t.angle%180?p.w:p.h)+2*halo}
}
export function pins(p:Part,t:Pose):Pad[]{
  return p.pads.map(d=>{
    const [dx,dy]=t.angle===0?[d.x,d.y]:t.angle===90?[-d.y,d.x]:t.angle===180?[-d.x,-d.y]:[d.y,-d.x]
    return {...d,id:p.ref+'.'+d.id,x:round(t.x+dx),y:round(t.y+dy),w:t.angle%180?d.h:d.w,h:t.angle%180?d.w:d.h}
  })
}
export function overlap(a:Rect,b:Rect){
  return Math.abs(a.x-b.x)<(a.w+b.w)/2-1e-8 && Math.abs(a.y-b.y)<(a.h+b.h)/2-1e-8
}
const finite=(v:number)=>Number.isFinite(v)&&Math.abs(v)<=200
export function validate(b:Board){
  function need(ok:unknown,code:string){if(!ok)throw Error(code)}
  const text=(x:string)=>typeof x==='string'&&x.length<=100&&x.trim().length>0
  const rect=(r:Rect)=>[r.x,r.y,r.w,r.h].every(finite)&&r.w>0&&r.h>0
  need(text(b.name)&&[b.width,b.height].every(n=>finite(n)&&n>=5&&n<=60),'BOARD_SIZE')
  need(Array.isArray(b.parts)&&b.parts.length>=2&&b.parts.length<=24,'PART_COUNT')
  need(Array.isArray(b.keepouts)&&b.keepouts.length<=24&&b.keepouts.every(r=>rect(r)&&r.x>=r.w/2&&r.y>=r.h/2&&r.x+r.w/2<=b.width+1e-6&&r.y+r.h/2<=b.height+1e-6),'KEEPOUT')
  const refs=new Set(),nets=new Map<string,number>(),all=new Map<string,string>()
  for(const p of b.parts){
    need(text(p.ref)&&/^[A-Z]+[0-9]+$/.test(p.ref)&&!refs.has(p.ref),'DUPLICATE_OR_INVALID_REF')
    refs.add(p.ref)
    need([p.mpn,p.supplier,p.footprint,p.group].every(text)&&typeof p.locked==='boolean'&&
      [undefined,'right','left','top','bottom'].includes(p.edge),'PART_FIELDS '+p.ref)
    need(rect({x:p.pose.x,y:p.pose.y,w:p.w,h:p.h})&&[0,90,180,270].includes(p.pose.angle),'POSE '+p.ref)
    need(Array.isArray(p.pads)&&p.pads.length>0&&p.pads.length<=64,'PADS '+p.ref)
    for(const [i,pad] of p.pads.entries()){
      const id=p.ref+'.'+pad.id
      need(text(pad.id)&&/^\d+$/.test(pad.id)&&!all.has(id)&&text(pad.net)&&typeof pad.oval==='boolean','PIN '+id)
      need(rect(pad)&&Math.min(pad.w,pad.h)>=.4&&Math.abs(pad.x)+pad.w/2<=p.w/2+1e-6&&Math.abs(pad.y)+pad.h/2<=p.h/2+1e-6,'PAD_ENVELOPE '+id)
      need(!p.pads.slice(0,i).some(q=>overlap(q,pad)),'PAD_OVERLAP '+id)
      all.set(id,pad.net);nets.set(pad.net,(nets.get(pad.net)??0)+1)
    }
  }
  need(all.size<=96,'PIN_LIMIT')
  for(const [net,n] of nets)need(n>=2,'SINGLE_PIN '+net)
  need(Array.isArray(b.links)&&b.links.length<=32,'LINKS')
  for(const l of b.links)need(Array.isArray(l)&&l.length===2&&l[0]!==l[1]&&all.has(l[0])&&all.get(l[0])===all.get(l[1]),'LINK_NET')
}
export function conflicts(b:Board,l:Layout){
  const issues:string[]=[],placed:[string,Rect][]=[]
  for(const p of b.parts){
    const t=l[p.ref]
    if(!t||!finite(t.x)||!finite(t.y)||![0,90,180,270].includes(t.angle)){issues.push('POSE '+p.ref);continue}
    if(p.locked&&(['x','y','angle'] as const).some(k=>t[k]!==p.pose[k]))issues.push('LOCK '+p.ref)
    const r=box(p,t)
    const edges:Record<string,number>={left:r.x-r.w/2,right:b.width-r.x-r.w/2,bottom:r.y-r.h/2,top:b.height-r.y-r.h/2}
    if(Math.min(...Object.values(edges))<margin-1e-7)issues.push('BOARD_EDGE '+p.ref)
    if(p.edge&&edges[p.edge]>2)issues.push('EDGE_ZONE '+p.ref)
    b.keepouts.forEach((a,i)=>{if(overlap(a,r))issues.push('KEEPOUT '+p.ref+' #'+(i+1))})
    for(const [ref,a] of placed)if(overlap(r,a))issues.push('OVERLAP '+ref+' / '+p.ref)
    placed.push([p.ref,r])
  }
  return issues
}
export function metrics(b:Board,l:Layout){
  const pads=b.parts.flatMap(p=>pins(p,l[p.ref]))
  const nets=new Map<string,Pad[]>(),byId=new Map<string,Pad>()
  for(const p of pads){
    if(!nets.has(p.net))nets.set(p.net,[])
    nets.get(p.net)!.push(p);byId.set(p.id,p)
  }
  let hpwl=0
  for(const group of nets.values()){
    const x=group.map(p=>p.x),y=group.map(p=>p.y)
    hpwl+=Math.max(...x)-Math.min(...x)+Math.max(...y)-Math.min(...y)
  }
  const links=b.links.map(([a,c])=>{
    const x=byId.get(a)!,y=byId.get(c)!
    return {from:a,to:c,mm:round(Math.hypot(x.x-y.x,x.y-y.y))}
  })
  const groups=new Map<string,XY[]>()
  for(const p of b.parts){if(!groups.has(p.group))groups.set(p.group,[]);groups.get(p.group)!.push(l[p.ref])}
  let locality=0
  for(const a of groups.values())for(let j=1;j<a.length;j++)locality+=Math.hypot(a[j].x-a[0].x,a[j].y-a[0].y)
  return {nets,hpwl:round(hpwl),links,energy:round(hpwl+links.reduce((n,q)=>n+1.8*q.mm,0)+locality*.25)}
}
