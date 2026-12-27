// Actual Budget45 component, controlled React state and offline API fixtures.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const base=path.resolve(__dirname,'../../frontend')
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'cp45-')),file=path.join(dir,'ui.cjs')
require(path.join(base,'node_modules/esbuild')).buildSync({stdin:{contents:`
 import {Budget45} from './src/studio/Budget45'
 import {renderToStaticMarkup as render} from 'react-dom/server'
 import assert from 'node:assert/strict'
 const React=require('react')
 export async function test(data){
  let p=data.project,state=[],saved,waiting=false,custom=false,boards
  async function api(q,path){
   assert.equal(path,'/api/studio/reopen')
   assert.equal(q.op,'budget45')
   assert.equal(q.archive,p.archive)
   if(q.receipt){
    if(q.receipt.ticket!==data.out.ticket)throw Error('RECEIPT_MISMATCH')
    return data.verified
   }
   if(q.confirm){
    assert.equal(q.confirm,data.out.ticket)
    return data.applied
   }
   if(q.text===data.low.report.text)return data.low
   assert.equal(q.text,data.out.report.text)
   return data.out
  }
  function tree(){
   const prior=React.useState
   let n=0
   React.useState=init=>{
    const i=n++
    if(i>=state.length)state.push(init)
    return [state[i],v=>state[i]=v]
   }
   try{return Budget45({p,api,custom,wait:b=>waiting=b,apply:(v,b)=>{p=v;boards=b;state=[]},save:(name,blob)=>saved=blob})}
   finally{React.useState=prior}
  }
  function find(el,type,label){
   if(!el?.props)return
   if(el.type===type&&(!label||el.props.children===label))return el
   for(const v of React.Children.toArray(el.props.children)){
    const b=find(v,type,label)
    if(b)return b
   }
  }
  async function click(label){
   const b=find(tree(),'button',label)
   assert(b&&!b.props.disabled,label)
   await b.props.onClick()
   assert.equal(waiting,false)
   assert(!render(tree()).includes('role="alert"'))
  }
  const confirm='确认改板并重新核价',preview='预览预算方案'
  const input=value=>find(tree(),'textarea').props.onChange({target:{value}})
  const upload=f=>find(tree(),'input').props.onChange({target:{files:[f]}})
  custom=true
  assert(!find(tree(),'button',preview))
  custom=false
  await click(preview)
  for(const v of ['12.6600','13.7200','13.1500','+1.0600','-0.5700','R12.1','MID1'])assert(render(tree()).includes(v),v)
  input(data.low.report.text)
  assert(!find(tree(),'button',confirm))
  await click(preview)
  assert(render(tree()).includes('0.1500')&&!find(tree(),'button',confirm))
  await click('改动 CH1')
  await click(preview)
  await click(confirm)
  assert.equal(boards,100)
  assert(render(tree()).includes(data.applied.project.sha256))
  await click('导出预算回执')
  assert.deepEqual(JSON.parse(await saved.text()),data.applied.receipt)
  state=[];p=data.applied.project
  await upload(saved)
  assert(render(tree()).includes('回执匹配'))
  await upload(new Blob(['{"ticket":"invalid"}']))
  assert(!render(tree()).includes('回执匹配')&&render(tree()).includes('未通过核对'))
 }`,resolveDir:base,loader:'tsx'},outfile:file,bundle:true,platform:'node',format:'cjs',
 jsx:'automatic',loader:{'.css':'empty'},define:{'process.env.NODE_ENV':'"production"'}})
const {test}=require(file)
fs.unlinkSync(file)
fs.rmdirSync(dir)
test(JSON.parse(fs.readFileSync(path.resolve(process.argv[2],'fixture.json'),'utf8'))).then(()=>{
 console.log('MATCH S45 React | block, edit, preview, apply, export, reopen and invalid receipt')
}).catch(err=>{console.error(err);process.exitCode=1})
