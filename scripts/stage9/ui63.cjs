// React handler and markup tests. Browser evidence is collected independently.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const base=path.resolve(__dirname,'../../frontend')
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'cp63-')),file=path.join(dir,'ui.cjs')
require(path.join(base,'node_modules/esbuild')).buildSync({stdin:{contents:`
 import {Active60} from './src/studio/Active60'
 import {renderToStaticMarkup as render} from 'react-dom/server'
 import assert from 'node:assert/strict'
 const React=require('react')
 export async function test(data){
  let main=[],saved
  const save=(name,blob)=>saved={name,blob}
  const api=async(q,path)=>{
   assert.equal(path,'/api/studio/reopen')
   assert.equal(q.op,'mcu63')
   if(q.action==='open'){
    if(q.archive!==data.z.project.archive)throw Error('MCU_BLOCKED')
    return q.boards===100?data.reopened:data.other
   }
   if(q.text==='PC4 接 LED')throw Error('PIN_CONFLICT_7')
   assert.equal(q.boards,100)
   const before=q.before!==null
   if(before)assert.equal(q.before,data.g.project.archive)
   assert.equal(q.text,before?'PA2 改为状态灯':'生成 ADC 采样板')
   if(q.action==='preview')return before?data.h:data.p
   assert.equal(q.ticket,before?data.h.ticket:data.p.ticket)
   return before?data.z:data.g
  }
  function hooks(state,make){
   const prior=React.useState
   let n=0
   React.useState=init=>{
    const i=n++
    if(i>=state.length)state.push(init)
    return [state[i],v=>state[i]=v]
   }
   try{return make()}finally{React.useState=prior}
  }
  function find(el,label){
   if(!el?.props)return
   if(el.type===label||el.props['aria-label']===label||el.props.children===label)return el
   for(const v of React.Children.toArray(el.props.children)){
    const hit=find(v,label)
    if(hit)return hit
   }
  }
  const root=()=>hooks(main,()=>Active60({api,save,mcu:true}))
  async function click(label){
   const b=find(root(),label)
   assert(b&&!b.props.disabled,label)
   await b.props.onClick()
  }
  function check(label){assert(render(root()).includes(label),label)}
  const cap=v=>find(root(),'MCU 板套数').props.onChange({target:{value:v}})
  const plan='预览MCU 板',go='确认生成MCU 板'
  await click(plan)
  check('9.7000')
  cap('99')
  assert(!find(root(),go))
  cap('100')
  await click(plan)
  await click(go)
  check('CP63_MCU_ADC.epro2')
  await click(plan)
  check('仅 U1.3 切换用途')
  check('暂停降本比较')
  await click(go)
  check('8.5300')
  check('CP63_MCU_LED.epro2')
  check('C5346354')
  check('LED_IO')
  check('U1.1 · UART_RX')
  check('PC2 · SCL')
  check('PD1 · SWIO')
  await click('PC4 接 LED')
  await click(plan)
  check('PC4 与 PD1 共脚')
  assert(!find(root(),go))
  check('CP63_MCU_LED.epro2')
  await click('撤销')
  check('CP63_MCU_ADC.epro2')
  await click('重做')
  await click('导出设计记录')
  assert.deepEqual(JSON.parse(await saved.blob.text()),data.z.receipt)
  await click('导出MCU 板工程')
  assert.equal(Buffer.from(await saved.blob.arrayBuffer()).toString('base64'),data.z.project.archive)
  const load=file=>find(root(),'重开 CP63').props.onChange({target:{files:[file]}})
  await load(saved.blob)
  assert(!find(root(),'导出设计记录'))
  cap('200')
  await click('重新核价')
  check('200 套')
  await load(new Blob(['bad']))
  check('工程未通过核对')
  check('CP63_MCU_LED.epro2')
 }`,resolveDir:base,loader:'tsx'},outfile:file,bundle:true,platform:'node',format:'cjs',
 jsx:'automatic',loader:{'.css':'empty'},define:{'process.env.NODE_ENV':'"production"'}})
const {test}=require(file)
fs.unlinkSync(file)
fs.rmdirSync(dir)
test(JSON.parse(fs.readFileSync(path.resolve(process.argv[2]),'utf8'))).then(()=>{
 console.log('MATCH S63 React | ADC LED, pin map, SWIO conflict, quantity reset, quotes, undo, redo, receipt, reopen, bad file')
}).catch(err=>{console.error(err);process.exitCode=1})
