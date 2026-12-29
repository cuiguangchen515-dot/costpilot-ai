// Offline React event tests against accept36 outputs. No DOM or browser claims.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const base=path.resolve(__dirname,'../../frontend')
const esbuild=require(path.join(base,'node_modules/esbuild'))
const out=fs.mkdtempSync(path.join(os.tmpdir(),'cp36-')),file=path.join(out,'render.cjs')
esbuild.buildSync({stdin:{contents:`
 import {Mixed33} from './src/studio/Mixed33'
 import {Native36,OptionPanel} from './src/studio/Review36'
 import {renderToStaticMarkup} from 'react-dom/server'
 import assert from 'node:assert/strict'
 const React=require('react')
 export async function test({a,b,d,q1,q2,rejected,restored}){
  const state=[],saved=[]
  let idx=0
  async function api(req,endpoint){
   if(req.op==='mix33_import'){
    assert.equal(endpoint,'/api/studio/reopen')
    if(req.archive===d.archive)return {project:d}
    assert.equal(req.archive,a.archive)
    return {project:a}
   }
   if(req.op==='review36'){
    assert.equal(endpoint,'/api/studio/reopen')
    assert.equal(req.count,100)
    if(req.archive===d.archive){
     assert.equal(req.previous,null)
     if(req.book!==null){
      assert.deepEqual(JSON.parse(req.book),a.quoteTemplate)
      assert.equal(rejected.status,'BLOCKED')
      throw Error(rejected.reason)
     }
     return {quote:restored}
    }
    assert.equal(req.book,null)
    if(req.archive===a.archive){assert.equal(req.previous,null); return {quote:q1}}
    assert.equal(req.archive,b.archive)
    assert.equal(req.previous,a.archive)
    return {quote:q2}
   }
   if(req.ticket==='test')return {project:b}
   assert.equal(req.text,'10k电阻改用厚声')
   assert.equal(req.provider,'local')
   assert.equal(req.consent,false)
   return {spec:b.spec,ticket:'test',provider:'local',parts:12}
  }
  function draw(){
   const prior=React.useState
   idx=0
   React.useState=initial=>{
    const k=idx++
    if(k>=state.length)state.push(initial)
    return [state[k],v=>state[k]=v]
   }
   try{return Mixed33({api,online:false,save:(name,data)=>saved.push({name,data})})}
   finally{React.useState=prior}
  }
  function find(el,fn){
   if(!el?.props)return
   if(fn(el))return el
   if([Native36,OptionPanel].includes(el.type))return find(el.type(el.props),fn)
   for(const child of React.Children.toArray(el.props.children)){
    const hit=find(child,fn)
    if(hit)return hit
   }
  }
  const render=()=>renderToStaticMarkup(draw())
  const tick=()=>new Promise(resolve=>setImmediate(resolve))
  async function click(text){
   const button=find(draw(),e=>e.type==='button'&&e.props.children===text)
   assert(button&&!button.props.disabled,text)
   await button.props.onClick()
   await tick()
   assert(!render().includes('role="alert"'))
  }
  const bytes=Buffer.from(a.archive,'base64')
  find(draw(),e=>e.props.accept==='.epro2').props.onChange({target:{files:[{size:bytes.length,arrayBuffer:async()=>Uint8Array.from(bytes).buffer}]}})
  await tick()
  assert(render().includes('原生 DRC 待验'))
  await click('下载本工程报价模板')
  assert.deepEqual(JSON.parse(await saved[0].data.text()),a.quoteTemplate)
  await click('重新核价')
  assert(render().includes('0.5700 USD'))
  await click('预览换料')
  assert(render().includes(a.file)&&!render().includes(b.file))
  await click('确认生成原理图和 PCB')
  const confirmed=render()
  assert(confirmed.includes(b.file)&&confirmed.includes('历史双轮通过')&&!confirmed.includes('导出核价记录'))
  await click('重新核价')
  const priced=render()
  assert(priced.includes('-0.5700')&&priced.includes('保留现版')&&!priced.includes('预览换料'))
  await click('导出核价记录')
  const report=JSON.parse(await saved[1].data.text())
  assert.equal(report.openedSHA256,b.sha256)
  assert.equal(report.quote.current.sha256,b.sha256)
  assert.equal(report.release,false)
  await click('撤销')
  assert(render().includes('原生 DRC 待验')&&!render().includes('导出核价记录'))
  await click('重做')
  assert(render().includes('历史双轮通过')&&!render().includes('导出核价记录'))
  const quad=renderToStaticMarkup(<Native36 p={d} download={()=>{}}/>)
  assert(quad.includes('8 个未绑定')&&quad.includes('TAP4')&&quad.includes('历史双轮通过'))
  state.length=0
  const fresh=Buffer.from(d.archive,'base64')
  find(draw(),e=>e.props.accept==='.epro2').props.onChange({target:{files:[{size:fresh.length,arrayBuffer:async()=>Uint8Array.from(fresh).buffer}]}})
  await tick()
  await click('重新核价')
  const initial=render()
  assert(initial.includes('3.0600')&&initial.includes('导出核价记录'))
  const select=async (data,size)=>{find(draw(),e=>e.props.accept==='.json').props.onChange({
   target:{files:[{name:'trio.json',size,text:async()=>data}]}})
   await tick()
  }
  const remove=async()=>{
   const button=find(draw(),e=>e.type==='button'&&Array.isArray(e.props.children)&&e.props.children[0]==='移除 ')
   assert(button)
   await button.props.onClick()
   await tick()
   assert(!render().includes('role="alert"')&&!render().includes('导出核价记录'))
  }
  for(const [bad,size] of [['not json',8],['{}',12001]]){
   await select(bad,size)
   assert(render().includes('data-testid="quote-error"')&&!render().includes('导出核价记录'))
  }
  await select(await saved[0].data.text(),saved[0].data.size)
  assert(!render().includes('role="alert"')&&!render().includes('3.0600'))
  const trigger=find(draw(),e=>e.type==='button'&&e.props.children==='重新核价')
  await trigger.props.onClick()
  await tick()
  const denied=render()
  assert.equal(denied.split('role="alert"').length,2)
  assert(denied.indexOf('data-testid="quote-error"')>denied.indexOf('aria-label="物料核价"'))
  assert(denied.includes('核价失败')&&denied.includes('未生成报价')&&!denied.includes('导出核价记录')&&!denied.includes('3.0600'))
  await remove()
  await click('重新核价')
  assert.equal(render(),initial)
  return priced
 }`,resolveDir:base,loader:'tsx'},outfile:file,bundle:true,platform:'node',format:'cjs',jsx:'automatic',
 loader:{'.css':'empty'},define:{'process.env.NODE_ENV':'"production"'}})
const {test}=require(file)
fs.unlinkSync(file)
fs.rmdirSync(out)
const root=path.resolve(process.argv[2])
const cases=Object.fromEntries(['a','b','d','q1','q2','rejected','restored'].map(k=>[k,JSON.parse(fs.readFileSync(path.join(root,k+'.json'),'utf8'))]))
test(cases).then(markup=>{
  fs.writeFileSync(path.join(root,'pricing.html'),markup)
  console.log('MATCH S36 component events | import, template, price, preview, confirm, export, undo, redo, quad, inline rejection, clear and restore')
}).catch(err=>{console.error(err);process.exitCode=1})
