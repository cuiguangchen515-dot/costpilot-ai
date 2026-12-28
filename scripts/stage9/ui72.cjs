// Render the actual CP72 controls against response fixtures. No network or browser calls.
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
const {Dialog72}=req('./src/studio/Dialog72.tsx')
let i=0, child=[], marker, saved
async function api(q,path){
 assert.equal(path,'/api/studio/reopen')
 assert.equal(q.op,'dialog72')
 assert.equal(q.family,'CP66')
 if(q.text==='六层板')throw Error('UNSUPPORTED')
 const expected=['先做100套','做一块双层板',null,'改成四层板','套数改为200套',null,'改成100套',null]
 assert.equal(q.action,expected[i]?'preview':'confirm')
 assert.equal(q.before,i<3?null:i<6?data[2].project.archive:data[5].project.archive)
 assert.equal(q.boards,i<6?100:200)
 if(expected[i]){
  assert.equal(q.provider,'local')
  assert.equal(q.consent,false)
  assert.equal(q.text,expected[i])
  assert.equal(q.prior,[1,4].includes(i)?data[i-1].ticket:null)
 }else assert.equal(q.ticket,data[i-1].ticket)
 return data[i++]
}
const save=(name,blob)=>{saved={name,blob}}
const root=()=>hooks(main,()=>Active60({api,save,route:true}))
const panel=()=>{
 const component=find(root(),Dialog72)
 assert(component)
 if(component.key!==marker){child=[];marker=component.key}
 return hooks(child,()=>Dialog72(component.props))
}
const click=async(label,fn=panel)=>{
 const el=find(fn(),label)
 assert(el&&!el.props.disabled,label)
 await el.props.onClick()
}
function write(s){find(panel(),'CP66 多轮指令').props.onChange({target:{value:s}})}
function shows(s){assert(render(panel()).includes(s),s)}
async function checkBoard(index){
 await click('导出布局工程',root)
 assert.equal(Buffer.from(await saved.blob.arrayBuffer()).toString('base64'),data[index].project.archive)
 await click('导出设计记录',root)
 assert.deepEqual(JSON.parse(await saved.blob.text()),data[index].receipt)
}
async function test(){
 await click('多轮修改',root)
 shows('DeepSeek 未启用')
 write('先做100套');await click('预览修改')
 shows('已记录 100 套')
 assert(!find(panel(),'确认应用修改'))
 write('做一块双层板');await click('更新预览');shows('33.6600 USD')
 assert(!find(root(),'导出布局工程'))
 await click('确认应用修改');await checkBoard(2)
 await click('改成四层板');await click('预览修改')
 write('套数改为200套')
 assert(find(panel(),'确认应用修改').props.disabled)
 await click('更新预览');shows('59.9600 USD');await checkBoard(2)
 await click('确认应用修改');await checkBoard(5)
 write('改成100套');await click('预览修改');shows('仅更新数量')
 await click('确认应用修改');await checkBoard(7)
 const {Parts69}=req('./src/studio/Parts69.tsx')
 const latest=find(root(),Parts69)
 await click('撤销',root);await checkBoard(5)
 assert.equal(find(root(),Parts69).props.boards,200)
 assert.notEqual(find(root(),Parts69).key,latest.key)
 await click('撤销',root);await checkBoard(2)
 await click('重做',root);await checkBoard(5)
 await click('重做',root);await checkBoard(7)
 write('六层板');await click('预览修改');shows('已确认工程未变')
 assert(!find(panel(),'确认应用修改'))
 await checkBoard(7)
 assert.equal(i,8)
 console.log('MATCH React S72 | 3 confirmed exports, revise, preview isolation, undo x2, redo x2, unsupported input')
}
test().catch(e=>{console.error(e);process.exitCode=1})
