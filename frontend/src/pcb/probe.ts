// A coarse two-layer connectivity experiment, never exported as copper geometry.
import {type Board,type Layout,type Pad,metrics,round} from './model'
export const grid=.25
type Route={net:string;from:string;to:string;points:number[][];length:number;vias:number;failure?:string}
type Task={net:string;a:Pad;b:Pad}
function tree(net:string,group:Pad[]){
  const left=group.slice(1),seen=[group[0]],out:Task[]=[]
  while(left.length){
    let cost=Infinity,from=seen[0],ix=0
    for(const a of seen)left.forEach((b,i)=>{
      const d=Math.hypot(a.x-b.x,a.y-b.y)
      if(d<cost){cost=d;from=a;ix=i}
    })
    const b=left.splice(ix,1)[0]
    seen.push(b);out.push({net,a:from,b})
  }
  return out
}

class Heap {
  data:{id:number;cost:number}[]=[]
  push(id:number,cost:number){
    let i=this.data.length
    while(i){
      const j=(i-1)>>1
      if(this.data[j].cost<=cost)break
      this.data[i]=this.data[j];i=j
    }
    this.data[i]={id,cost}
  }
  pop(){
    const top=this.data[0],v=this.data.pop()!
    if(this.data.length){
      let i=0
      while(i*2+1<this.data.length){
        let j=i*2+1
        if(j+1<this.data.length&&this.data[j+1].cost<this.data[j].cost)j++
        if(this.data[j].cost>=v.cost)break
        this.data[i]=this.data[j];i=j
      }
      this.data[i]=v
    }
    return top.id
  }
}

export function probe(b:Board,layout:Layout,reverse=false,priority=""){
  const {nets}=metrics(b,layout)
  const cols=Math.floor(b.width/grid)+1,rows=Math.floor(b.height/grid)+1,size=cols*rows
  const base=new Uint8Array(2*size),via=new Uint8Array(size)
  const grouped=[...nets.entries()].sort(([a],[c])=>Number(/^(VIN|VOUT|5V)$/.test(c))-Number(/^(VIN|VOUT|5V)$/.test(a)))
  if(reverse)grouped.reverse()
  if(priority)grouped.sort(([a],[c])=>Number(c===priority)-Number(a===priority))
  const pads=[...nets.values()].flat()
  const coord=(i:number)=>[(i%cols)*grid,Math.floor(i%size/cols)*grid,Math.floor(i/size)]
  const snap=(p:Pad)=>Math.round(p.y/grid)*cols+Math.round(p.x/grid)
  const rect=(x:number,y:number,w:number,h:number,mark:(i:number)=>void)=>{
    const minX=Math.max(0,Math.ceil((x-w/2)/grid)),maxX=Math.min(cols-1,Math.floor((x+w/2)/grid))
    for(let j=Math.max(0,Math.ceil((y-h/2)/grid));j<=Math.min(rows-1,Math.floor((y+h/2)/grid));j++)
      for(let i=minX;i<=maxX;i++)mark(j*cols+i)
  }
  for(let i=0;i<size;i++){
    const [x,y]=coord(i)
    if(Math.min(x,y,b.width-x,b.height-y)<.5)base[i]=base[i+size]=1
    if(Math.min(x,y,b.width-x,b.height-y)<.75)via[i]=1
  }
  for(const r of b.keepouts){
    rect(r.x,r.y,r.w+.6,r.h+.6,i=>{base[i]=base[i+size]=1})
    rect(r.x,r.y,r.w+1.2,r.h+1.2,i=>{via[i]=1})
  }
  for(const p of pads)rect(p.x,p.y,p.w+1.2,p.h+1.2,i=>{via[i]=1})
  const paths:Route[]=[]
  const distance=new Float64Array(2*size),prev=new Int32Array(2*size),closed=new Uint8Array(2*size)
  let remaining=300000
  for(const [net,group] of grouped){
    const blocked=base.slice()
    for(const p of pads)if(p.net!==net)rect(p.x,p.y,p.w+.6,p.h+.6,i=>{blocked[i]=1})
    const used=new Set<number>(),holes=new Set<number>()
    for(const {a,b:goal} of tree(net,group)){
      const path:Route={net,from:a.id,to:goal.id,points:[],length:0,vias:0};paths.push(path)
      const start=snap(a),end=snap(goal)
      if(blocked[start]||blocked[end]){path.failure='PAD_ACCESS';continue}
      const open=new Heap()
      open.push(start,0);distance.fill(Infinity);distance[start]=0;prev[start]=-1;closed.fill(0)
      const ex=end%cols,ey=Math.floor(end/cols)
      while(open.data.length&&remaining>0){
        const u=open.pop()
        if(closed[u])continue
        closed[u]=1;remaining--
        if(u===end)break
        const relax=(v:number,step:number)=>{
          if(closed[v]||blocked[v])return
          const g=distance[u]+step+(prev[u]>=0&&u-prev[u]!==v-u ? .48 : 0)
          if(g>=distance[v])return
          distance[v]=g;prev[v]=u
          const dx=Math.abs(ex-v%cols),dy=Math.abs(ey-Math.floor(v%size/cols))
          open.push(v,g+Math.max(dx,dy)+.4142*Math.min(dx,dy)+(v>=size?12:0))
        }
        for(let y=-1;y<=1;y++)for(let x=-1;x<=1;x++){
          if(!x&&!y)continue
          if(x&&y&&(blocked[u+x]||blocked[u+y*cols]))continue
          relax(u+y*cols+x,x&&y?Math.SQRT2:1)
        }
        if(!via[u%size]||holes.has(u%size))relax(u<size?u+size:u-size,12)
      }
      if(!closed[end]){path.failure=remaining<=0?'SEARCH_LIMIT':'NO_GRID_PATH';continue}
      let len=0
      for(let i=end;i!==-1;i=prev[i]){
        used.add(i)
        const [x,y,z]=coord(i)
        path.points.push([x,y,z])
        if(prev[i]===-1)break
        const [px,py,pz]=coord(prev[i])
        if(z!==pz){
          holes.add(i%size);path.vias++
          rect(x,y,1.5,1.5,k=>{via[k]=1})
        }else len+=Math.hypot(x-px,y-py)
      }
      path.length=round(len);path.points.reverse()
    }
    for(const i of used){
      const [x,y,z]=coord(i)
      rect(x,y,1,1,k=>{base[k+z*size]=1;via[k]=1})
    }
    for(const i of holes){
      const [x,y]=coord(i)
      rect(x,y,1.5,1.5,k=>{base[k]=base[k+size]=1})
    }
  }
  const failures=paths.filter(p=>p.failure)
  const length=round(paths.reduce((n,p)=>n+p.length,0))
  const vias=new Set(paths.flatMap(p=>p.points.filter((v,i,a)=>i&&v[2]!==a[i-1][2]).map(v=>v.slice(0,2).join(',')))).size
  return {paths,total:paths.length,routed:paths.length-failures.length,length,vias,
    order:grouped.map(x=>x[0]),netCount:nets.size,connectedNets:nets.size-new Set(failures.map(p=>p.net)).size}
}
