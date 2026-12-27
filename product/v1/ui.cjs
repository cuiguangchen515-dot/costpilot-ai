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
  let main=[],saved
  const save=(name,blob)=>saved={name,blob}
  const api=async(q,path)=>{
   if(q.op==='review36'){
    assert.equal(path,'/api/studio/reopen')
    assert.equal(q.count,100)
    assert.equal(q.archive,q.previous?data.issued.project.archive:data.sample.project.archive)
    return q.previous?data.after:data.before
   }
   assert.equal(q.op,'mix33')
   if(q.sample==='FFL')return data.sample
   if(q.ticket){assert.equal(q.ticket,data.plan.ticket);return data.issued}
   assert.equal(q.text,'把CH1改成两级低通')
   assert.deepEqual(q.before,data.sample.project.spec)
   return data.plan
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
  async function click(label){
   const b=find(root(),label)
   assert(b&&!b.props.disabled,label)
   await b.props.onClick()
  }
  function check(label){assert(render(root()).includes(label),label)}
  await click('打开三路示例')
  check('12.9900')
  check('CP42_FFL_F_G.epro2')
  await click('把CH1改成两级低通')
  await click('预览变更')
  await click('确认生成原理图和 PCB')
  check('CP42_TFL_F_G.epro2')
  await click('重新核价')
  check('14.0500')
  check('电路已变，暂停降本比较')
  await click('导出 .epro2')
  assert.equal(saved.name,data.issued.project.file)
  assert.equal(Buffer.from(await saved.blob.arrayBuffer()).toString('base64'),data.issued.project.archive)
  await click('撤销')
  check('CP42_FFL_F_G.epro2')
  await click('重做')
  check('CP42_TFL_F_G.epro2')
 }`,resolveDir:base,loader:'tsx'},outfile:file,bundle:true,platform:'node',format:'cjs',
 jsx:'automatic',loader:{'.css':'empty'},define:{'process.env.NODE_ENV':'"production"'}})
const {test}=require(file)
fs.unlinkSync(file)
fs.rmdirSync(dir)
test(JSON.parse(fs.readFileSync(path.resolve(process.argv[2]),'utf8'))).then(()=>{
 console.log('PASS   React sample, quote, edit, export, undo, redo')
}).catch(err=>{console.error(err);process.exitCode=1})
