import {useState} from 'react'
import type {Review} from './Review36'
import type {Census} from './Origin39'
import './header42.css'

export type Change42={
 previousSHA256:string,currentSHA256:string,current:string,header:Review['connectors'],
 originBefore:Census,originAfter:Census,nets:number
}
type Props={
 p:Review & {file:string,archive:string,sha256:string,headerReceipt?:Change42},
 api:(body:object,path?:string)=>Promise<any>,apply:(obj:any)=>void,wait:(v:boolean)=>void,
 save:(name:string,data:Blob)=>void
}

export function Header42({p,api,apply,wait,save}:Props){
 const [preview,show]=useState<{report:Change42,ticket:string}>(),[err,error]=useState('')
 const bound=p.connectors.binding==='CAD_PROFILE',report=preview?.report||p.headerReceipt
 async function request(confirm?:string){
  wait(true);error('')
  try {
   const a=await api({op:'header42',archive:p.archive,...(confirm?{confirm}:{})},'/api/studio/reopen')
   const receipt:Change42=confirm?a.receipt:a.report
   if(receipt.previousSHA256!==p.sha256||receipt.header.code!=='C5160785')throw Error()
   if(confirm){
    if(!preview||receipt.currentSHA256!==preview.report.currentSHA256||a.project.sha256!==receipt.currentSHA256)throw Error()
    show(undefined)
    apply({...a.project,headerReceipt:receipt})
   }else if(a.ticket)show(a)
   else throw Error()
  }catch{show(undefined);error('工程或接插件资料已变化，无法应用。请重新预览。')}
  finally{wait(false)}
 }
 return <section className="h42" aria-label="国产排针">
  <div className="b30-bar"><strong>{bound?'已采用德艺隆排针':'国产排针 · 独立封装'}</strong>
   <span>C5160785 · {p.connectors.sites.length} 个位号</span>
   {!bound&&!preview&&<button onClick={()=>request()}>预览接插件变更</button>}
   {bound&&p.headerReceipt&&<button onClick={()=>save('S42_'+p.file+'_header.json',new Blob([JSON.stringify(p.headerReceipt,null,2)],{type:'application/json'}))}>导出接插件变更</button>}
  </div>
  {err&&<p role="alert">{err}</p>}
  {!bound&&!preview&&<p>可将未绑定接口改为 2.54 mm 立贴排针，生成 CP42 副本并保留当前版本。</p>}
  {(bound||preview)&&<>
   <p><a href="https://jlcpcb.com/partdetail/DEALON-DZ254S_11_0248/C5160785" target="_blank" rel="noreferrer">DZ254S-11-02-48 ↗</a>　
   <a href={(preview?.report.header||p.connectors).drawing} target="_blank" rel="noreferrer">封装图 ↗</a>　顶视 1 脚左上接信号，2 脚右下接地。</p>
   <p>焊盘 {bound?'':'2.51 × 1.00 → '}2.90 × 1.02 mm，长边按 5.80 mm 总跨度对半推算。机械配合及批次产地待核实。</p>
   {report&&<p>{report.current}　大陆品牌位号 {report.originBefore.mainland} → {report.originAfter.mainland} / {report.originAfter.total}　保留 {report.nets} 网</p>}
   {preview&&<>
    <p>同步更新原理图、PCB 和走线端点。确认后清除旧报价输入并切换到纯国产筛选，需重新比价。撤销可回到原工程。</p>
    <div className="b30-bar"><button className="cp-primary" onClick={()=>request(preview.ticket)}>确认生成 CP42 副本</button>
    <button onClick={()=>show(undefined)}>取消变更</button></div>
   </>}
  </>}
 </section>
}
