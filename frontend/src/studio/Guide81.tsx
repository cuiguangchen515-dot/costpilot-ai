import {useRef} from 'react'
import './guide81.css'

export function Guide81({onMcu}:{onMcu:()=>void}){
 const dialog=useRef<HTMLDialogElement>(null)
 return <>
  <button type="button" aria-haspopup="dialog" className="cp-outline" onClick={()=>dialog.current?.showModal()}>使用指南</button>
  <dialog ref={dialog} className="cp-dialog guide81" aria-labelledby="guide81-title">
   <div className="cp-rail">
    <strong>CostPilot AI · V1.0 RC1</strong>
    <button type="button" onClick={()=>dialog.current?.close()}>关闭 ×</button>
   </div>
   <h2 id="guide81-title">从模拟输入改到状态灯</h2>
   <p>在同一块 MCU 板上，试一次生成、改图和核价。示例使用 100 套，采用本地规则。</p>
   <ol>
    <li><b>生成初版</b>在「MCU 最小系统」点「多轮修改」，输入 <code>PA2 改为 ADC 输入 100 套</code>，预览后确认。选择 ADC_IN 检查 U1.3 和 J5.1。</li>
    <li><b>核对成本</b>点「核对品牌与用料」查看原方案及替代料。导出 MCU 板工程和核价报告，保留这一版。</li>
    <li><b>修改并联查</b>输入 <code>PA2 改为状态灯</code>，核对移除 J5、新增 D1 和 R3，再确认。点 U1.3 · LED_IO，切换原理图和 PCB。需要时可撤销。</li>
    <li><b>重新核价</b>再次核对品牌与用料，另存工程和报告。用「重开 CP63」打开该版，再「对照上次核价报告」。选择对应工程和套数的公开参考价 JSON。</li>
   </ol>
   <aside>刷新前先导出，页面不会自动保存。候选料只供复核，未写回工程。功能不同不能直接比较降本，元件参考价不含制板和贴装。</aside>
   <div className="guide81-end"><button type="button" className="cp-primary" onClick={()=>{dialog.current?.close();onMcu()}}>进入 MCU 最小系统</button></div>
  </dialog>
 </>
}
