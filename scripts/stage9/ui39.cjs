// Exercise actual component handlers against accept39's offline responses. No browser.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const base=path.resolve(__dirname,'../../frontend'),root=path.resolve(process.argv[2])
const esbuild=require(path.join(base,'node_modules/esbuild'))
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'cp39-')),file=path.join(temp,'check.cjs')
esbuild.buildSync({stdin:{contents:`
 import {Supply39} from './src/studio/Supply39'
 import {renderToStaticMarkup} from 'react-dom/server'
 import assert from 'node:assert/strict'
 const React=require('react')
 export async function run({a,preview,generated,after,pair,files}){
  let inputs=[],p=a,state=[],saved=[],busy=false
  const api=async(body,endpoint)=>{
   assert.equal(endpoint,'/api/studio/reopen')
   assert.equal(body.op,'source39')
   assert.equal(body.count,100)
   assert.equal(body.archive,p.archive)
   if(body.files.length===2){
    assert.deepEqual(body.files,files.map(text=>({format:'csv',text})))
    return {report:pair,ticket:'sample'}
   }
   if(body.files.length)throw Error('SUPPLY_BOOK')
   if(body.confirm){
    assert.equal(body.confirm,preview.ticket)
    assert.equal(body.vendor,'LCSC')
    return generated
   }
   return p===a?preview:after
  }
  function tree(){
   let idx=0
   const old=React.useState
   React.useState=init=>{
    const i=idx++
    if(i>=state.length)state.push(init)
    return [state[i],v=>state[i]=v]
   }
   try{return Supply39({p,lot:'100',inputs,locked:false,api,wait:v=>busy=v,setInputs:v=>inputs=v,
       apply:v=>{p=v;state=[]},save:(n,d)=>saved.push([n,d])})}
   finally{React.useState=old}
  }
  function find(el,fn){
   if(!el?.props)return
   if(fn(el))return el
   for(const child of React.Children.toArray(el.props.children)){
    const hit=find(child,fn)
    if(hit)return hit
   }
  }
  const markup=()=>renderToStaticMarkup(tree())
  async function click(text){
   const btn=find(tree(),el=>el.type==='button'&&el.props.children===text)
   assert(btn&&!btn.props.disabled,text)
   await btn.props.onClick()
   assert.equal(busy,false)
  }
  async function choose(list){
   const el=find(tree(),x=>x.props.multiple)
   el.props.onChange({target:{files:list.map((s,i)=>({name:'TEST_'+i+'.csv',size:s.length,text:async()=>s}))}})
   await new Promise(resolve=>setImmediate(resolve))
  }
  assert(markup().includes('C327204')&&markup().includes('C137754'))
  await click('下载 CSV 模板')
  assert.equal(await saved[0][1].text(),a.supplyTemplates.csv)
  await choose(['bad'])
  await click('计算组合与预览')
  assert(markup().includes('报价无效')&&!markup().includes('确认应用此方案'))
  await choose(files)
  await click('计算组合与预览')
  const vendors=markup()
  assert(vendors.includes('TEST-A')&&vendors.includes('TEST-B')&&vendors.includes('库存不足'))
  await click('清除供应商表')
  assert(!markup().includes('导出比价明细'))
  await click('计算组合与预览')
  const before=markup()
  assert.equal(p,a)
  assert(before.includes('2.1100')&&before.includes('0.6500')&&before.includes('C11'))
  await click('导出比价明细')
  assert.deepEqual(JSON.parse(await saved[1][1].text()),preview.report)
  await click('确认应用此方案')
  assert.equal(p.sha256,generated.project.sha256)
  assert(markup().includes('已应用换料')&&!markup().includes('确认应用此方案'))
  await click('导出换料记录')
  assert.equal(JSON.parse(await saved[2][1].text()).currentSHA256,p.sha256)
  await click('计算组合与预览')
  assert(markup().includes('现版已是最低小计')&&!markup().includes('确认应用此方案'))
  return {before,vendors,after:markup()}
 }`,resolveDir:base,loader:'tsx'},outfile:file,platform:'node',format:'cjs',bundle:true,jsx:'automatic',
 loader:{'.css':'empty'},define:{'process.env.NODE_ENV':'"production"'}})
const {run}=require(file)
fs.unlinkSync(file);fs.rmdirSync(temp)
const cases=Object.fromEntries(['a','preview','generated','after','pair'].map(k=>[k,JSON.parse(fs.readFileSync(path.join(root,k+'.json'),'utf8'))]))
cases.files=['A','B'].map(k=>fs.readFileSync(path.join(root,'TEST_'+k+'.csv'),'utf8'))
run(cases).then(pages=>{
 for(const [key,content] of Object.entries(pages))fs.writeFileSync(path.join(root,key+'.html'),content)
 console.log('MATCH S39 React | CSV, invalid book, vendor stock, preview, export, confirm, receipt, reprice')
}).catch(e=>{console.error(e);process.exitCode=1})
