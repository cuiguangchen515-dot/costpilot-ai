// Render the actual CP69 controls against response fixtures. No network or browser calls.
const path=require('node:path'), fs=require('node:fs'), assert=require('node:assert/strict')
const front=path.resolve(__dirname,'../../frontend')
const req=require('node:module').createRequire(path.join(front,'package.json'))
const ts=req('typescript'), React=req('react'), {renderToStaticMarkup:render}=req('react-dom/server')

for(const ext of ['.tsx','.ts']) require.extensions[ext]=(m,file)=>{
 const code=ts.transpileModule(fs.readFileSync(file,'utf8'),{fileName:file,compilerOptions:{
   target:ts.ScriptTarget.ES2020,jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.CommonJS}}).outputText
 m._compile(code,file)
}
require.extensions['.css']=()=>{}
const {Active60}=req('./src/studio/Active60.tsx')

const data=JSON.parse(fs.readFileSync(process.argv[2],'utf8'))
const main=[]
function hooks(state,fn){
 const orig=React.useState
 let i=0
 React.useState=v=>{
  const j=i++
  if(j>=state.length)state.push(v)
  return [state[j],next=>{state[j]=next}]
 }
 try{return fn()}finally{React.useState=orig}
}
function find(el,label){
 if(!el?.props)return
 if(el.type===label||el.props['aria-label']===label||el.props.children===label)return el
 for(const v of React.Children.toArray(el.props.children)){
  const hit=find(v,label)
  if(hit)return hit
 }
}
const {Parts69}=req('./src/studio/Parts69.tsx')
const state=[],p=data.project
let saved
const save=(name,blob)=>{saved={name,blob}}
async function api(q,url){
 assert.equal(url,'/api/studio/reopen')
 if(q.op==='layout66'){
  assert.equal(q.action,'open')
  if(q.archive!==p.archive)throw Error('ROUTE_BLOCKED')
  return {status:'IMPORTED',project:p}
 }
 assert.equal(q.op,'parts69')
 assert.equal(q.family,'CP66')
 assert.equal(q.boards,100)
 assert.equal(q.archive,p.archive)
 if(q.csv===null)return data.reference
 if(!q.csv.includes('DEMO'))throw Error('TAX')
 return data.imported
}
const outer=()=>hooks(main,()=>Active60({api,route:true,save}))
main.push([p],0)
const panel=find(outer(),Parts69)
assert(panel)
const root=()=>hooks(state,()=>Parts69(panel.props))
const click=label=>find(root(),label).props.onClick()
const upload=text=>find(root(),'导入报价').props.onChange({target:{files:[new Blob([text])]}})
const shows=text=>assert(render(root()).includes(text),text)
const dest=process.argv[3]
async function dump(name){
 if(dest)fs.writeFileSync(path.join(dest,name),Buffer.from(await saved.blob.arrayBuffer()),{flag:'wx'})
}
async function test(){
 await click('核对品牌与用料')
 for(const s of ['33.6600 USD','32.9500 USD','32.8300 USD','9/11','11/11','厚声','台湾','公开参考'])shows(s)
 const buttons=root().props.children[2].props.children[1].props.children
 assert.equal(buttons.length,6)
 buttons[3].props.onClick()
 shows('有效容量');shows('复核温漂')
 click('导出复核 BOM')
 assert.equal((await saved.blob.text()).split('REVIEW_REQUIRED').length,4)
 await dump('review.csv')
 click('导出核价报告')
 assert.equal(JSON.parse(await saved.blob.text()).selected,data.reference.report.mainlandLowest)
 await dump('report.json')
 click('下载报价模板')
 assert.equal(await saved.blob.text(),data.reference.template)
 await upload('DEMO');shows('模拟测试')
 click('导出核价报告');await dump('demo.json')
 click('导出复核 BOM');await dump('demo_review.csv')
 await upload('invalid');shows('必须逐行声明含税')
 assert(!find(root(),'导出核价报告'))
 await click('核对品牌与用料');shows('公开参考')
 // Same SHA and quantity must still reset the quote on successful reopen.
 const open=blob=>find(outer(),'重开 CP66').props.onChange({target:{files:[blob]}})
 const board=new Blob([Buffer.from(p.archive,'base64')])
 let key=panel.key
 await open(new Blob(['invalid']))
 assert.equal(find(outer(),Parts69).key,key,'failed import should preserve active quote')
 for(let i=0;i<14;i++){
  await open(board)
  const next=find(outer(),Parts69).key
  assert.notEqual(next,key,'stale quote on same-file reopen '+i)
  key=next
 }
 for(const label of ['撤销','重做']){
  find(outer(),label).props.onClick()
  const next=find(outer(),Parts69).key
  assert.notEqual(next,key,'history should reset quote')
  key=next
 }
 console.log('MATCH same-file reopen x14, undo, redo, failed import')
 find(outer(),'布局套数').props.onChange({target:{value:'200'}})
 assert.notEqual(find(outer(),Parts69).key,key)
 find(outer(),'布局套数').props.onChange({target:{value:'0'}})
 assert(!find(outer(),Parts69))
 console.log('MATCH React S69 | compare, source switch, report, BOM, template, invalidation')
}
test().catch(e=>{console.error(e);process.exitCode=1})
