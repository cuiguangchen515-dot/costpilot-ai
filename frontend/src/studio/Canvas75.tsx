import {useEffect,useLayoutEffect,useRef,type ReactNode} from 'react'

export type Probe={
 net:string,refId:string,pin:string,zoom:number,locate:number,
 pick:(net:string,refId?:string,pin?:string)=>void
}

const useCanvasLayout=typeof window==='undefined'?useEffect:useLayoutEffect

// Locate by the actual rendered terminal or pad. Fall back to the geometry
// anchor when a net is selected or the active layer hides the top pads.
export function Canvas75({probe,anchor,children,board=false}:{
 probe:Probe,anchor?:number[],children:ReactNode,board?:boolean
}){
 const box=useRef<HTMLDivElement>(null)
 const [x,y]=anchor??[.5,.5]
 useCanvasLayout(()=>{
  const el=box.current
  if(!el||probe.zoom===1)return
  const center=()=>{
   if(!el.clientWidth||!el.clientHeight)return
   const rect=el.getBoundingClientRect()
   const target=probe.pin?Array.from(el.querySelectorAll('[data-pin]'))
    .find(v=>v.getAttribute('data-pin')===probe.pin)?.getBoundingClientRect():null
   const left=target?el.scrollLeft+target.left+target.width/2-rect.left-el.clientLeft:x*el.scrollWidth
   const top=target?el.scrollTop+target.top+target.height/2-rect.top-el.clientTop:y*el.scrollHeight
   el.scrollTo({left:left-el.clientWidth/2,top:top-el.clientHeight/2,behavior:'instant'})
  }
  center()
  const frame=requestAnimationFrame(center)
  const observer=new ResizeObserver(center)
  observer.observe(el)
  if(el.firstElementChild)observer.observe(el.firstElementChild)
  return ()=>{cancelAnimationFrame(frame);observer.disconnect()}
 },[probe.zoom,x,y,probe.pin,probe.net,probe.refId,probe.locate])
 return <div ref={box} className={'iv75-canvas z'+probe.zoom+(board?' iv75-pcb':'')}
  tabIndex={probe.zoom>1?0:undefined} role="region" aria-label={board?'PCB 画布':'原理图画布'}>
  <div>{children}</div>
 </div>
}
