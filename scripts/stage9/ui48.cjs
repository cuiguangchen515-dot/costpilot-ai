// Render and interact with Board48 using actual server fixtures from accept48.py.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const base=path.resolve(__dirname,'../../frontend')
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'cp48-')),file=path.join(dir,'ui.cjs')
require(path.join(base,'node_modules/esbuild')).buildSync({stdin:{contents:`
 import {Board48} from './src/studio/Board48'
 import {renderToStaticMarkup as render} from 'react-dom/server'
 import assert from 'node:assert/strict'
 const React=require('react')
 export async function test(data){
  let state=[],saved,waiting=false,proof=data.proof
  async function api(q,path){
   assert.equal(path,'/api/studio/reopen')
   assert.equal(q.op,'board48')
   assert.equal(q.archive,data.project.archive)
   if(q.action==='replay'){
    if(!JSON.parse(q.raw).report)throw Error('REPLAY_MISMATCH')
    return data.replay
   }
   assert.deepEqual(q.proof45,data.proof)
   if(q.action==='calculate'){
    const fees=JSON.parse(q.raw).batches.C.amounts
    if(fees.assembly===null)return data.gap
    assert.equal(fees.assembly,300000)
    return data.changed
   }
   return data[q.action]
  }
  function tree(){
   const prior=React.useState
   let n=0
   React.useState=init=>{
    const i=n++
    if(i>=state.length)state.push(init)
    return [state[i],v=>state[i]=v]
   }
   try{return Board48({p:data.project,api,proof,wait:b=>waiting=b,save:(name,blob)=>saved=blob})}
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
  const change=value=>find(tree(),'模拟贴装费').props.onChange({target:{value}})
  const replay=f=>find(tree(),'复核整板记录').props.onChange({target:{files:[f]}})
  await click('导出整板报价模板')
  assert.equal(JSON.parse(await saved.text()).mode,'USER')
  await click('试算模拟报价')
  const html=render(tree())
  for(const s of ['模拟数据','157.0000','170.0000','173.0000','增加 3.0000','减少 5.0000'])assert(html.includes(s),s)
  await click('导出整板记录')
  assert.deepEqual(JSON.parse(await saved.text()),data.demo.packet)
  change('-1')
  assert(find(tree(),'重算模拟费用').props.disabled&&!find(tree(),'导出整板记录'))
  change('30')
  await click('重算模拟费用')
  assert(render(tree()).includes('165.0000'))
  change('')
  await click('重算模拟费用')
  assert(render(tree()).includes('INCOMPLETE')&&!render(tree()).includes('同功能换料后'))
  state=[];proof=undefined
  await replay(saved)
  assert(render(tree()).includes('整板记录匹配'))
  await replay(new Blob(['{}']))
  assert(!render(tree()).includes('整板记录匹配')&&render(tree()).includes('复算未通过'))
 }`,resolveDir:base,loader:'tsx'},outfile:file,bundle:true,platform:'node',format:'cjs',
 jsx:'automatic',loader:{'.css':'empty'},define:{'process.env.NODE_ENV':'"production"'}})
const {test}=require(file)
fs.unlinkSync(file)
fs.rmdirSync(dir)
test(JSON.parse(fs.readFileSync(path.resolve(process.argv[2],'fixture48.json'),'utf8'))).then(()=>{
 console.log('MATCH S48 React | template, DEMO, sign, stale, invalid and missing fee, export and fresh-page replay')
}).catch(err=>{console.error(err);process.exitCode=1})
