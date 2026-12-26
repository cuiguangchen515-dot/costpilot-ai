// Render the actual selector, simulate controlled radio/button events using real offline response fixtures.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const root=path.resolve(process.argv[2]),base=path.resolve(__dirname,'../../frontend')
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'cp391-')),file=path.join(dir,'ui.cjs')
require(path.join(base,'node_modules/esbuild')).buildSync({stdin:{contents:`
 import {Supply39} from './src/studio/Supply39'
 import {OriginPanel} from './src/studio/Origin39'
 import {renderToStaticMarkup as render} from 'react-dom/server'
 import assert from 'node:assert/strict'
 const React=require('react')
 export async function test(data){
  let p=data.a,mode='cost',state=[],saved,waiting=false
  async function api(q,path){
   assert.equal(path,'/api/studio/reopen')
   assert.equal(q.op,'source39')
   assert.equal(q.mode,mode)
   assert.equal(q.archive,p.archive)
   if(q.confirm){
    assert.equal(mode,'domestic')
    assert.equal(q.confirm,data.domestic.ticket)
    return data.applied
   }
   return data[mode]
  }
  function tree(){
   const prior=React.useState
   let n=0
   React.useState=init=>{
    const i=n++
    if(i>=state.length)state.push(init)
    return [state[i],v=>state[i]=v]
   }
   try{return Supply39({p,mode,select:k=>{mode=k;state=[]},lot:'100',inputs:[],locked:false,
    setInputs(){},wait:b=>waiting=b,apply:v=>{p=v;state=[]},save:(name,blob)=>saved=blob,api})}
   finally{React.useState=prior}
  }
  function button(el,text){
   if(!el?.props)return
   if(el.type===OriginPanel)return button(el.type(el.props),text)
   if(el.type==='button'&&el.props.children===text)return el
   for(const v of React.Children.toArray(el.props.children)){
    const b=button(v,text)
    if(b)return b
   }
  }
  async function click(label){
   const b=button(tree(),label)
   assert(b&&!b.props.disabled,label)
   await b.props.onClick()
   assert.equal(waiting,false)
   assert(!render(tree()).includes('role="alert"'))
  }
  const pages={}
  for(const [label,value] of [['最低成本','2.1000'],['纯国产','已停止推荐'],['高可靠性','2.6800'],['国产优先','2.3300']]){
   await click(label)
   assert(!button(tree(),'确认应用此方案'))
   await click('计算组合与预览')
   const html=pages[mode]=render(tree())
   assert(html.includes(value)&&html.includes('16.67%'))
   assert.equal(!!button(tree(),'确认应用此方案'),mode!=='strict')
   if(mode==='strict')assert(html.includes('J1、J2、J3、J4、J5、J6'))
   if(mode==='domestic')assert(html.includes('50.00%')&&html.includes('50 V'))
  }
  await click('确认应用此方案')
  pages.applied=render(tree())
  assert(pages.applied.includes('国产优先')&&pages.applied.includes('50.00%'))
  await click('导出品牌统计')
  const record=JSON.parse(await saved.text())
  assert.equal(record.sha256,p.sha256)
  assert.equal(record.origin.unknown,6)
  assert.equal(record.origin.mainland,6)
  await click('导出换料记录')
  assert.equal(JSON.parse(await saved.text()).mode,'domestic')
  return pages
 }`,resolveDir:base,loader:'tsx'},outfile:file,bundle:true,platform:'node',format:'cjs',
 jsx:'automatic',loader:{'.css':'empty'},define:{'process.env.NODE_ENV':'"production"'}})
const {test}=require(file)
fs.unlinkSync(file)
fs.rmdirSync(dir)
test(JSON.parse(fs.readFileSync(path.join(root,'policies.json'),'utf8'))).then(pages=>{
 for(const [k,v] of Object.entries(pages))fs.writeFileSync(path.join(root,k+'.html'),v)
 console.log('MATCH S39.1 React | four selectors, stale plan cleared, block, confirm and both exports')
}).catch(err=>{console.error(err);process.exitCode=1})
