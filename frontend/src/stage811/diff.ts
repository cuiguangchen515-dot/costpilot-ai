import type {Board,Track,Via,loadBoard} from './read'
export type Input=Awaited<ReturnType<typeof loadBoard>>
export const mm=(n:number)=>n/10000
const ordered=(t:Track)=>t.a[0]>t.b[0]||t.a[0]===t.b[0]&&t.a[1]>t.b[1]?{...t,a:t.b,b:t.a}:t
function subtract<T>(a:T[],b:T[],key:(x:T)=>string){
 const counts=new Map<string,number>()
 for(const item of b){const k=key(item);counts.set(k,(counts.get(k)??0)+1)}
 return a.filter(item=>{
  const k=key(item),q=counts.get(k)
  if(!q)return true
  counts.set(k,q-1)
  return false
 })
}
const tk=(t:Track)=>JSON.stringify([t.layer,t.net,t.w,t.a,t.b])
const vk=(v:Via)=>JSON.stringify([v.net,v.x,v.y,v.d,v.hole])
function spans(rows:Track[]){
 const map=new Map<string,{a:number,b:number}[]>()
 for(const t of rows){
  const [x,y]=t.a,[u,v]=t.b
  const m=x===u?2:(v-y)/(u-x)
  const key=JSON.stringify([t.layer,t.net,t.w,m,m===2?x:y-m*x])
  const group=map.get(key)??[]
  group.push({a:x===u?y:x,b:x===u?v:u})
  map.set(key,group)
 }
 const merged:string[]=[],overlap:Track[]=[]
 for(const [key,group] of map){
  const [layer,net,w,m,c]=JSON.parse(key)
  const point=(v:number)=>m===2?[c,v]:[v,m*v+c]
  const events=new Map<number,number>()
  for(const {a,b} of group){
   events.set(a,(events.get(a)??0)+1)
   events.set(b,(events.get(b)??0)-1)
  }
  let depth=0,start=0,prev=0
  for(const [at,change] of [...events].sort(([a],[b])=>a-b)){
   if(depth>1)overlap.push({layer,net,w,a:point(prev),b:point(at)})
   if(!depth)start=at
   depth+=change
   if(!depth)merged.push(JSON.stringify([key,start,at]))
   prev=at
  }
 }
 return {signature:JSON.stringify(merged.sort()),overlap}
}
export function describe(input:Input){
 const {name,hash,board}=input
 return {name,sha256:hash,format:board.format,layers:board.layers,tracks:board.tracks.length,vias:board.vias.length}
}
export function toMM(t:Track){
 return {net:t.net,layer:t.layer,width:mm(t.w),from:t.a.map(mm),to:t.b.map(mm)}
}
function viaMM(v:Via){return {net:v.net,x:mm(v.x),y:mm(v.y),diameter:mm(v.d),drill:mm(v.hole)}}
export function compareRoutes(a:Board,b:Board){
 const x=a.tracks.map(ordered),y=b.tracks.map(ordered)
 const ax=spans(x),by=spans(y)
 const left=subtract(x,y,tk),right=subtract(y,x,tk)
 const viaA=subtract(a.vias,b.vias,vk),viaB=subtract(b.vias,a.vias,vk)
 const layersMatch=JSON.stringify(a.layers)===JSON.stringify(b.layers)
 const sameSpan=ax.signature===by.signature
 const status:'ROUTES_MATCH'|'SAME_SPANS'|'ROUTE_DIFF'=!layersMatch||viaA.length||viaB.length||!sameSpan?'ROUTE_DIFF':
  left.length||right.length?'SAME_SPANS':'ROUTES_MATCH'
 return {status,layersMatch,sameSpan,left,right,viaA,viaB,overlapA:ax.overlap,overlapB:by.overlap}
}
export function report(a:Input,b:Input,d:ReturnType<typeof compareRoutes>){
 return {version:'S8.11',scope:'LINE_AND_THROUGH_VIA_ONLY',unit:'mm',resolution:0.0001,
  release:false,nativeDRC:'NOT_RUN',status:d.status,layersMatch:d.layersMatch,sameSpan:d.sameSpan,
  a:describe(a),b:describe(b),left:d.left.map(toMM),right:d.right.map(toMM),
  viaA:d.viaA.map(viaMM),viaB:d.viaB.map(viaMM),overlapA:d.overlapA.map(toMM),overlapB:d.overlapB.map(toMM)}
}
