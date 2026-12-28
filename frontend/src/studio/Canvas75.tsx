import {useEffect,useRef,type ReactNode} from 'react'

export type Probe={
 net:string,refId:string,pin:string,zoom:number,
 pick:(net:string,refId?:string,pin?:string)=>void
}

// Scroll the real SVG, keeping the engineering coordinates unchanged.
export function Canvas75({probe,anchor,children,board=false}:{
 probe:Probe,anchor?:number[],children:ReactNode,board?:boolean
}){
 const box=useRef<HTMLDivElement>(null)
 const [x,y]=anchor??[.5,.5]
 useEffect(()=>{
  const el=box.current
  if(!el)return
  const center=()=>{
   el.scrollLeft=x*el.scrollWidth-el.clientWidth/2
   el.scrollTop=y*el.scrollHeight-el.clientHeight/2
  }
  center()
  const observer=new ResizeObserver(center)
  observer.observe(el)
  return ()=>observer.disconnect()
 },[probe.zoom,x,y,probe.pin,probe.net,probe.refId])
 return <div ref={box} className={'iv75-canvas z'+probe.zoom+(board?' iv75-pcb':'')}
  tabIndex={probe.zoom>1?0:undefined} role="region" aria-label={board?'PCB 画布':'原理图画布'}>
  <div>{children}</div>
 </div>
}
