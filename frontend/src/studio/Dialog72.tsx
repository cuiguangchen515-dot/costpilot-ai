import {useState} from 'react'
import {mcuReason} from './Mcu63'
import './dialog72.css'

type Turn={provider:string,variant:string|null,boards:number|null}
type Info={family:string,variant:string,boards:number,previous:string|null,previousBoards:number,
 before:string|null,kind:'CREATE'|'CHANGE'|'QUANTITY',file:string,turns:Turn[],
 counts:{parts:number,nets:number},referenceUSD10000:number|null,added?:string[],removed?:string[]}
type Draft={ticket:string,info?:Info,boards?:number,turns?:Turn[]}
type Props={family:string,archive:string|null,sha:string|null,boards:number,live:boolean,
 api:(body:object,path?:string)=>Promise<any>,apply:(project:any)=>void,lock:(value:boolean)=>void,
 history:{variant:string,quote:{boards:number},receipt?:object}[]}
const label:Record<string,string>={'2L':'双层板','4L':'四层板',ADC:'PA2 模拟输入',LED:'PA2 状态灯',G2:'增益 ×2',G3:'增益 ×3'}
const samples:Record<string,string[]>={CP66:['做一块双层板','改成四层板','改回双层板'],
 CP63:['PA2 改为 ADC 输入','PA2 改为状态灯','PA2 同时接 ADC 和 LED'],
 CP60:['增益改成两倍','增益改成三倍']}
const errors:Record<string,string>={...mcuReason,UNSUPPORTED:'这页暂不支持这条完整指令。请参考下方示例，分步修改。',
 TEXT:'请用单行指令，多个要求用逗号分隔。',COUNT:'套数须为 1 到 10000 的整数。',CONFLICT:'一轮只选一个方案和一个套数，请重新说明。',
 NO_CHANGE:'与当前工程和套数相同，无需修改。',WRONG_BASE:'指令中的原方案与当前版本不符，请核对后再修改。',NEED_BASE:'请先指定初始方案，再切换到另一种。',NEED_TARGET:'请在本轮写明方案。',
 STALE:'预览已过期或工程已变，请重新预览。',TURN_LIMIT:'已达八轮，请重新说明目标。',
 ARCHIVE:'工程无法回读，请使用本工作台导出的原件。',MODEL_RESPONSE:'模型返回格式异常，请重新预览或改用本地模式。',
 MODEL_MISMATCH:'模型提取结果与本地校验不符，已停止修改。',NETWORK_ERROR:'连接失败，本轮未执行。',TIMEOUT:'请求超时，未自动重试。',
 MODEL_FAILED:'DeepSeek 调用失败，请检查本地服务配置。',LIVE_DISABLED:'当前环境未启用 DeepSeek。'}
function summary(info:Info){
 if(info.kind==='QUANTITY')return '仅更新数量和参考价，原理图与 PCB 文件保持不变。'
 if(info.kind==='CREATE')return '确认后生成独立的原理图和 PCB。'
 if(info.family==='CP66')return '保留元件与功能，重建叠层、走线和覆铜区。原生 DRC 需重新检查。'
 if(info.family==='CP63')return 'U1.3 切换用途。移除 '+info.removed?.join('、')+'，新增 '+info.added?.join('、')+'。功能改变，暂停降本比较。'
 return '只改 R3，保留网络与走线。增益改变，暂停降本比较。'
}
export function Dialog72({family,archive,sha,boards,live,api,apply,lock,history}:Props){
 const [input,write]=useState('')
 const [draft,setDraft]=useState<Draft>()
 const [alert,warn]=useState('')
 const [online,allow]=useState(false)
 const [busy,pending]=useState(false)
 const info=draft?.info,turns=info?.turns??draft?.turns??[]
 const current=history[history.length-1]
 const last=(current?.receipt as {dialog72?:Info}|undefined)?.dialog72
 const pair:Record<string,string[]>={CP66:['2L','4L'],CP63:['ADC','LED'],CP60:['G2','G3']}
 const choices=[...samples[family],'套数改为 200 套',...((draft?.info||current)?['换成另一种']:[])]
 async function send(action:'preview'|'cancel'|'confirm'){
  if(busy)return
  const text=input.trim()
  if(action==='preview'&&!text)return
  const consent=live&&online
  const base={op:'dialog72',action,family,boards,before:archive}
  const body=action==='cancel'?{op:'dialog72',action,ticket:draft?.ticket}:action==='confirm'?
   {...base,ticket:draft?.ticket}:{...base,text,prior:draft?.ticket??null,provider:consent?'deepseek':'local',consent}
  lock(true);pending(true);warn('');allow(false)
  try{
   const r=await api(body,'/api/studio/reopen')
   if(r.status==='CANCELLED'){setDraft(undefined);write('');return}
   if(action==='preview'&&['PREVIEW','NEEDS_INPUT'].includes(r.status)&&r.ticket){
    if(r.info&&(r.info.before!==sha||r.info.family!==family))throw Error('STALE')
    setDraft(r);write('');return
   }
   if(action==='confirm'&&info&&r.status==='GENERATED'&&r.project.sha256===r.receipt.sha256&&
      r.project.variant===info.variant&&r.project.quote.boards===info.boards&&r.receipt.dialog72.before===sha){
    setDraft(undefined);apply({...r.project,receipt:r.receipt});return
   }
   throw Error('STALE')
  }catch(e){
   setDraft(undefined)
   const key=e instanceof Error?e.message:''
   warn((errors[key]||'校验失败，请重新描述需求。')+' 本轮预览已清除，已确认工程未变。')
  }finally{pending(false);lock(false)}
 }
 return <div className="d72">
 <div className="d72-line"><strong>多轮修改</strong>
 <span>{current?label[current.variant]+' · '+boards+' 套':'待创建 · '+boards+' 套'}</span></div>
 {last&&!draft&&<p role="status">当前版本 · {last.kind==='QUANTITY'?'已保留工程并更新套数':last.kind==='CHANGE'?'已更新设计':'已生成设计'} · {last.turns.length} 轮输入{last.referenceUSD10000!=null?' · 元件参考 '+(last.referenceUSD10000/10000).toFixed(4)+' USD':''}</p>}
 {history.length>1&&<p className="d72-trail">已确认或重开　{history.slice(-4).map(v=>label[v.variant]+' '+v.quote.boards+' 套').join(' → ')}</p>}
 <p>可以先给套数，再补方案。确认前继续输入可修正预览。切换输入模式会清空草稿。</p>
 {turns.length>0&&<ol>{turns.map((t,i)=><li key={i}>{t.provider==='deepseek'?'DeepSeek 已核对':'本地解析'} · {[t.variant&&label[t.variant],t.boards&&t.boards+' 套'].filter(Boolean).join('，')}</li>)}</ol>}
 {draft&&!info&&<p role="status">已记录 {draft.boards} 套。请选择{pair[family].map(v=>label[v]).join('或')}。</p>}
 {info&&<div className="d72-view" role="status">
 <b>待确认　{label[info.variant]} · {info.boards} 套</b>
 <p>{info.file} · {info.counts.parts} 件 · {info.counts.nets} 网</p>
 <p>{summary(info)}</p>
 <p>{info.referenceUSD10000==null?'元件参考价未齐':'元件参考小计 '+(info.referenceUSD10000/10000).toFixed(4)+' USD'} · 整板未核价，未核实节省。</p>
 <button className="cp-primary" disabled={busy||!!input.trim()} onClick={()=>send('confirm')}>确认应用修改</button>
 {input.trim()&&<span>　请先预览修正，或清空输入。</span>}</div>}
 {alert&&<p role="alert">{alert}</p>}
 <div className="b30-bar">{choices.map(t=><button key={t} onClick={()=>{write(t);warn('');allow(false)}}>{t}</button>)}</div>
 <textarea aria-label={family+' 多轮指令'} rows={2} maxLength={120} value={input}
 placeholder={draft?'例如，改成 200 套':'例如，'+samples[family][0]+'，100 套'}
 onChange={e=>{write(e.target.value);allow(false);warn('')}}/>
 {live?<label><input type="checkbox" checked={online} onChange={e=>allow(e.target.checked)}/>本轮使用 DeepSeek 核对，发送本句、板型、当前方案与套数。最多一次付费调用。</label>:
 <small>本地规则 · DeepSeek 未启用</small>}
 <div className="b30-bar"><button className="cp-primary" disabled={busy||!input.trim()} onClick={()=>send('preview')}>{draft?'更新预览':'预览修改'}</button>
 {draft&&<button disabled={busy} onClick={()=>send('cancel')}>取消预览</button>}
 {busy&&<span role="status">正在校验…</span>}</div>
 </div>
}
