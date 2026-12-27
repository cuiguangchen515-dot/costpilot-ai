// React handler and markup tests. Browser evidence is collected independently.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const base=path.resolve(__dirname,'../../frontend')
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'cp57-')),file=path.join(dir,'ui.cjs')
require(path.join(base,'node_modules/esbuild')).buildSync({stdin:{contents:`
 import {Native54} from './src/studio/Native54'
 import {Channel57} from './src/studio/Compare57'
 import {Mixed33} from './src/studio/Mixed33'
 import {Native36} from './src/studio/Review36'
 import {renderToStaticMarkup as render} from 'react-dom/server'
 import assert from 'node:assert/strict'
 const React=require('react')
 export async function test(data){
  let main=[],local=[],saved, key
  const save=(name,blob)=>saved={name,blob}
  async function api(q,path){
   assert.equal(path,'/api/studio/reopen')
   assert.equal(q.op,q.action==='inspect'?'native54':'native57')
   if(q.source!==data.source)throw Error('DRIFT54')
   if(q.action==='inspect')return data.opened
   if(q.action==='replay'){
    assert.equal(q.archive,data.issued.project.archive)
    if(JSON.parse(q.raw).report.sameFunctionDelta!==data.matched.report.sameFunctionDelta)throw Error('REPLAY54')
    return data.matched
   }
   assert.equal(q.boards,100)
   assert.equal(q.capUSD,180000)
   if(q.action==='confirm'){
    assert.equal(q.ticket,data.preview.ticket)
    return data.issued
   }
   if(q.text==='保持功能比价')return q.minRating===75?data.keep:data.same
   assert.equal(q.text,data.preview.report.text)
   return q.minRating===75?data.locked:data.preview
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
  const root=()=>hooks(main,()=>Mixed33({online:false,api,save}))
  function tree(){
   const el=find(root(),Native54)
   if(key!==el.key){key=el.key;local=[]}
   return hooks(local,()=>Native54(el.props))
  }
  const has=t=>render(tree()).includes(t)
  async function click(label){
   const b=find(tree(),label)||find(root(),label)
   assert(b&&!b.props.disabled,label)
   await b.props.onClick()
  }
  const upload=(label,content)=>find(tree(),label).props.onChange({target:{files:[new Blob([content])]}})
  const file=Buffer.from(data.source,'base64'),load='核对嘉立创回存件',preview='预览回存改板',go='确认生成改板副本'
  await upload(load,'bad')
  assert(has('设计内容与模板不同')&&!has(go))
  await upload(load,file)
  assert(has('S54 原件匹配'))
  function change(name,value){find(tree(),name).props.onChange({target:{value}})}
  change('回存元件上限','18')
  await click('保持功能比价')
  await click(preview)
  assert(has('保留原设计')&&!has(go))
  change('最低额定耐压','50')
  await click(preview)
  assert(has('-0.2800')&&has(go))
  change('最低额定耐压','75')
  assert(!has(go))
  await click('新增第四路')
  await click(preview)
  assert(has('超出 0.4100')&&has('低于所选耐压')&&!has(go))
  change('最低额定耐压','50')
  await click(preview)
  for(const t of ['5.4200','-0.5600','18.4100','17.8500','12 处引脚','C115324',go])assert(has(t),t)
  change('新增通道功能','新增第四路红灯')
  assert(!has(go))
  change('新增通道功能','新增第四路两级低通')
  await click(preview)
  await click(go)
  assert(has('已生成副本'))
  await click('下载改板工程')
  assert.equal(saved.name,data.issued.project.file)
  assert.equal(Buffer.from(await saved.blob.arrayBuffer()).toString('base64'),data.issued.project.archive)
  await click('导出改板记录')
  assert.equal(saved.name,'S57_CP42_FFLT_H_G.epro2_edit.json')
  const raw=await saved.blob.text()
  const state=[]
  const channel=()=>hooks(state,()=>Channel57(find(root(),Channel57).props))
  assert(render(channel()).includes('MID4'))
  find(channel(),'R42 · 10k').props.onClick()
  assert(render(channel()).includes('C115324')&&render(channel()).includes('#ffde79'))
  find(channel(),'CH3').props.onClick()
  assert(render(channel()).includes('TAP3')&&!render(channel()).includes('#ffde79'))
  assert.deepEqual(JSON.parse(raw),data.issued.receipt)
  await click('撤销')
  const previous=find(root(),Native36)
  assert.equal(previous.props.p.spec.lanes,'FFL')
  await click('重做')
  assert.equal(find(root(),Native36).props.p.spec.lanes,'FFLT')
  assert(render(find(root(),Native36)).includes('原生 DRC 待验'))
  await upload(load,file)
  await upload('复核改板记录',raw)
  assert(has('改板记录匹配'))
  const wrong=JSON.parse(raw)
  wrong.report.sameFunctionDelta=-10000
  await upload('复核改板记录',JSON.stringify(wrong))
  assert(has('改板记录复核失败')&&!has('改板记录匹配'))
 }`,resolveDir:base,loader:'tsx'},outfile:file,bundle:true,platform:'node',format:'cjs',
 jsx:'automatic',loader:{'.css':'empty'},define:{'process.env.NODE_ENV':'"production"'}})
const {test}=require(file)
fs.unlinkSync(file)
fs.rmdirSync(dir)
test(JSON.parse(fs.readFileSync(path.resolve(process.argv[2],'fixture57.json'),'utf8'))).then(()=>{
 console.log('MATCH S57 React | rating, expansion, delta, reset, issue, CH4/R42, CH3, undo, redo, files, rejection')
}).catch(err=>{console.error(err);process.exitCode=1})
