import {type Layout,type Board,type Part,type Pose,initial,box,metrics,conflicts,round,validate,margin,halo} from './model'
import {probe,grid} from './probe'
export const seeds=[6,42,73]
function random(seed:number){
  let state=seed>>>0
  return ()=>{state=(Math.imul(1664525,state)+1013904223)>>>0;return state/4294967296}
}
const key=(l:Layout)=>JSON.stringify(l)
function measure(b:Board,l:Layout,seed:number){
  const {hpwl,energy,links}=metrics(b,l),issues=conflicts(b,l)
  const routes=issues.length?[]:[probe(b,l),probe(b,l,true)]
  if(routes.length&&routes.every(r=>r.routed<r.total)){
    const first=routes[0].paths.find(p=>p.failure)!
    routes.push(probe(b,l,false,first.net))
  }
  const rank=(r:ReturnType<typeof probe>)=>r.length+3*r.vias
  routes.sort((a,c)=>c.routed-a.routed||rank(a)-rank(c))
  const trial=routes[0]??null
  const score=round(energy+(trial?.length??0)*.35+(trial?.vias??0)*2)
  return {seed,hpwl,energy,links,layout:l,issues,trial,score,
    complete:!!trial&&trial.total===trial.routed,
    orders:routes.map(r=>({order:r.order,routed:r.routed,total:r.total,length:r.length,vias:r.vias}))}
}
export type Candidate=ReturnType<typeof measure>
function compare(a:Candidate,c:Candidate){
  return Number(c.complete)-Number(a.complete)||a.issues.length-c.issues.length||
    (c.trial?.routed??0)-(a.trial?.routed??0)||a.score-c.score||a.seed-c.seed
}
function start(b:Board,rand:()=>number){
  const l=initial(b)
  if(!conflicts(b,l).length)return l
  const settled=b.parts.filter(p=>p.locked)
  if(conflicts({...b,parts:settled},l).length)return l
  for(const p of b.parts.filter(p=>!p.locked).sort((x,y)=>y.w*y.h-x.w*x.h)){
    settled.push(p)
    for(let i=0;i<800;i++){
      if(!conflicts({...b,parts:settled},l).length)break
      l[p.ref]=move(b,p,l[p.ref],rand,1,true)
    }
  }
  return l
}
function move(b:Board,p:Part,t:Pose,rand:()=>number,fraction:number,jump=false):Pose{
  const angle=rand()<.27?90*Math.floor(rand()*4):t.angle
  const r=box(p,{...t,angle})
  function axis(size:number,extent:number,old:number,lo:string,hi:string){
    const min=margin+extent/2,max=size-min
    const a=p.edge===hi?Math.max(min,max-1.5):min
    const z=p.edge===lo?Math.min(max,min+1.5):max
    const delta=.25*Math.round((rand()*2-1)*Math.max(1.5,fraction*size))
    const v=jump||rand()<.08?Math.round((a+rand()*(z-a))*4)/4:old+delta
    return round(Math.min(z,Math.max(a,v)))
  }
  return {x:axis(b.width,r.w,t.x,'left','right'),y:axis(b.height,r.h,t.y,'bottom','top'),angle}
}
function anneal(b:Board,seed:number,stream=seed){
  const rand=random(stream),free=b.parts.filter(p=>!p.locked)
  let l=start(b,rand)
  if(!free.length||conflicts(b,l).length)return measure(b,l,seed)
  let e=metrics(b,l).energy
  const pool:{l:Layout;e:number}[]=[{l,e}]
  const steps=36,perStep=Math.min(280,45*b.parts.length)
  const t0=Math.max(1,e/b.parts.length*.35)
  for(let k=0;k<steps;k++){
    const temp=t0*Math.pow(.012/t0,k/(steps-1))
    let best={l,e}
    for(let j=0;j<perStep;j++){
      const p=free[Math.floor(rand()*free.length)]
      const next={...l,[p.ref]:move(b,p,l[p.ref],rand,1-k/steps)}
      if(conflicts(b,next).length)continue
      const v=metrics(b,next).energy
      if(v<=e||rand()<Math.exp((e-v)/temp)){
        l=next;e=v
        if(v<best.e)best={l,e}
      }
    }
    pool.push(best)
  }
  // Probe distinct low-cost minima and retry network order before accepting one.
  const selected:Layout[]=[]
  for(const c of pool.sort((a,z)=>a.e-z.e)){
    if(selected.some(a=>free.every(p=>{
      const t=c.l[p.ref],q=a[p.ref]
      return t.angle===q.angle&&Math.hypot(t.x-q.x,t.y-q.y)<.5
    })))continue
    selected.push(c.l)
    if(selected.length===6)break
  }
  const tried:Candidate[]=[]
  for(const v of selected){
    tried.push(measure(b,v,seed))
    if(tried.length>=3&&tried.some(c=>c.complete))break
  }
  return tried.sort(compare)[0]
}
export function solve(b:Board){
  validate(b)
  const original=measure(b,initial(b),0)
  const runs=seeds.map(seed=>[anneal(b,seed),anneal(b,seed,seed+1009)].sort(compare)[0])
  const ranked=[original,...runs].sort(compare)
  const best=ranked[0]
  const scores=runs.map(r=>r.score).sort((x,y)=>x-y)
  const spread=round((scores[2]-scores[0])/Math.max(.000001,scores[1]))
  const stable=runs.every(c=>c.complete)&&spread<=.15
  const status=!best.complete?'BLOCKED':stable?'TRIAL_READY':'REVIEW'
  const handoff=best.complete?{
    kind:'S5_PLACEMENT_INPUT',unit:'mm',frame:'bottom-left / Y up / CCW',layer:'TOP',
    input:b,placement:best.layout,changed:key(best.layout)!==key(original.layout),
    approval:'REQUIRES_NATIVE_REVIEW',nativeDRC:'NOT_RUN',copper:'NOT_GENERATED'
  }:null
  return {version:'S4.1',status,original,runs,winner:best.seed,stable,median:scores[1],spread,
    rules:{grid,margin,halo,trialLayers:2,spreadLimit:.15},handoff}
}
export type Result=ReturnType<typeof solve>
