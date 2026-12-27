// React handler and markup tests. Browser evidence is collected independently.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const base=path.resolve(__dirname,'../../frontend')
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'cp51-')),file=path.join(dir,'ui.cjs')
require(path.join(base,'node_modules/esbuild')).buildSync({stdin:{contents:`
 import {Choice51,Replay51} from './src/studio/Choice51'
 import {renderToStaticMarkup as render} from 'react-dom/server'
 import assert from 'node:assert/strict'
 const React=require('react')
 export async function test(data){
  let state=[],saved,waiting=false,component=Choice51,demo=true
  async function api(q,path){
   assert.equal(path,'/api/studio/reopen')
   assert.equal(q.op,'choice51')
   if(q.action==='replay'){
    assert.equal(q.archive,data.issued.project.archive)
    if(!JSON.parse(q.raw).base)throw Error('CHOICE_MATCH')
    return data.replay
   }
   assert.equal(q.archive,data.project.archive)
   assert.deepEqual(JSON.parse(q.raw),data.packet)
   if(q.action==='template')return {status:'TEMPLATE',template:data.template}
   if(q.action==='confirm'){
    assert.equal(q.ticket,data.preview.ticket)
    assert.equal(q.cap,'170')
    return data.issued
   }
   if(q.addon==='short')return {...data.preview,report:data.gap}
   if(q.addon==='bad')throw Error('DIFFERENT_TERMS')
   assert.equal(q.addon,'DEMO')
   return q.cap==='166'?{...data.preview,report:data.over}:data.preview
  }
  function tree(){
   const prior=React.useState
   let n=0
   React.useState=init=>{
    const i=n++
    if(i>=state.length)state.push(init)
    return [state[i],v=>state[i]=v]
   }
   try{return component({p:component===Choice51?data.project:data.issued.project,packet:data.packet,demo,
    api,wait:b=>waiting=b,save:(name,blob)=>saved={name,blob}})}
   finally{React.useState=prior}
  }
  function find(el,label){
   if(!el?.props)return
   if(el.props['aria-label']===label||el.props.children===label)return el
   for(const v of React.Children.toArray(el.props.children)){
    const hit=find(v,label)
    if(hit)return hit
   }
  }
  async function click(label){
   const b=find(tree(),label)
   assert(b&&!b.props.disabled,label)
   await b.props.onClick()
   assert(!waiting&&!render(tree()).includes('role="alert"'))
  }
  const change=value=>find(tree(),'整批上限').props.onChange({target:{value}})
  const upload=(label,content)=>find(tree(),label).props.onChange({target:{files:[new Blob([content])]}})
  const has=t=>render(tree()).includes(t)
  const generate='确认生成 D 版副本', test='试算备选方案', download='下载 D 版工程'
  await click('导出备选报价模板')
  assert.deepEqual(JSON.parse(await saved.blob.text()),data.template)
  await click(test)
  for(const v of ['173.0000','167.0000','13.7100','6.0000','3.0000','C2906982',generate])assert(has(v),v)
  assert(!has(download))
  change('166')
  assert(!has(generate)&&!has('167.0000'))
  await click(test)
  assert(has('两版都超出')&&!has(generate))
  change('-5')
  assert(find(tree(),test).props.disabled)
  change('170')
  await upload('导入备选报价','short')
  assert(has('库存不足')&&!has(generate))
  await upload('导入备选报价','bad')
  assert(has('报价条件')&&!has('库存不足'))
  await click(test)
  await click(generate)
  await click(download)
  assert.equal(saved.name,data.issued.project.file)
  assert.equal(Buffer.from(await saved.blob.arrayBuffer()).toString('base64'),data.issued.project.archive)
  await click('导出换料记录')
  const raw=await saved.blob.text()
  assert.deepEqual(JSON.parse(raw),data.issued.receipt)
  change('171')
  assert(!has(download)&&!has(generate))
  state=[];demo=false
  assert(!find(tree(),test)&&find(tree(),'导入备选报价').props.disabled)
  state=[];component=Replay51
  await upload('复核换料记录',raw)
  assert(has('换料记录匹配')&&has('167.0000'))
  await upload('复核换料记录','{}')
  assert(has('复核失败')&&!has('换料记录匹配')&&!has('167.0000'))
 }`,resolveDir:base,loader:'tsx'},outfile:file,bundle:true,platform:'node',format:'cjs',
 jsx:'automatic',loader:{'.css':'empty'},define:{'process.env.NODE_ENV':'"production"'}})
const {test}=require(file)
fs.unlinkSync(file)
fs.rmdirSync(dir)
test(JSON.parse(fs.readFileSync(path.resolve(process.argv[2],'fixture51.json'),'utf8'))).then(()=>{
 console.log('MATCH S51 React | cap, preview, invalidation, missing stock, confirm, downloads, replay, rejection')
}).catch(err=>{console.error(err);process.exitCode=1})
