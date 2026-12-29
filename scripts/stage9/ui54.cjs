// React handler and markup tests. Browser evidence is collected independently.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const base=path.resolve(__dirname,'../../frontend')
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'cp54-')),file=path.join(dir,'ui.cjs')
require(path.join(base,'node_modules/esbuild')).buildSync({stdin:{contents:`
 import {Native54} from './src/studio/Native54'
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
   assert.equal(q.op,'native54')
   if(q.source!==data.source)throw Error('DRIFT54')
   if(q.action==='inspect')return data.opened
   if(q.action==='replay'){
    assert.equal(q.archive,data.issued.project.archive)
    if(!JSON.parse(q.raw).ticket)throw Error('REPLAY54')
    return data.matched
   }
   assert.equal(q.boards,100)
   assert.equal(q.capUSD,140000)
   if(q.action==='confirm'){
    assert.equal(q.ticket,data.preview.ticket)
    return data.issued
   }
   return q.text===data.preview.report.text?data.preview:data.over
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
  assert(has('后续补证 8 网')&&has('CP42_TVL_F_G'))
  await click('第二路改两级低通')
  await click(preview)
  assert(!has(go)&&has('超出 1.1100'))
  await click('前两路改一级低通')
  assert(!has('超出'))
  await click(preview)
  for(const t of ['12.9900','余量 1.0100','C21','R23','10 处引脚','暂停降本比较',go])assert(has(t),t)
  const setCap=value=>find(tree(),'回存元件上限').props.onChange({target:{value}})
  setCap('12')
  assert(!has(go))
  setCap('14')
  await click(preview)
  await click(go)
  assert(has('已生成副本'))
  await click('下载改板工程')
  assert.equal(saved.name,data.issued.project.file)
  assert.equal(Buffer.from(await saved.blob.arrayBuffer()).toString('base64'),data.issued.project.archive)
  await click('导出改板记录')
  const raw=await saved.blob.text()
  assert.deepEqual(JSON.parse(raw),data.issued.receipt)
  await click('撤销')
  const previous=find(root(),Native36)
  assert.equal(previous.props.p.spec.lanes,'TVL')
  const html=render(previous)
  assert(html.includes('飞线未记录')&&html.includes('后续补证'))
  await click('重做')
  assert.equal(find(root(),Native36).props.p.spec.lanes,'FFL')
  assert(render(find(root(),Native36)).includes('原生 DRC 待验'))
  await upload(load,file)
  await upload('复核改板记录',raw)
  assert(has('改板记录匹配'))
  await upload('复核改板记录','{}')
  assert(has('改板记录复核失败')&&!has('改板记录匹配'))
 }`,resolveDir:base,loader:'tsx'},outfile:file,bundle:true,platform:'node',format:'cjs',
 jsx:'automatic',loader:{'.css':'empty'},define:{'process.env.NODE_ENV':'"production"'}})
const {test}=require(file)
fs.unlinkSync(file)
fs.rmdirSync(dir)
test(JSON.parse(fs.readFileSync(path.resolve(process.argv[2],'fixture54.json'),'utf8'))).then(()=>{
 console.log('MATCH S54 React | import, cap, stale, delta, issue, downloads, undo, redo, replay, rejection')
}).catch(err=>{console.error(err);process.exitCode=1})
