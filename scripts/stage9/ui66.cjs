// Render the actual CP66 controls against response fixtures. No network or browser calls.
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
const {RouteBoard}=req('./src/studio/Routes66.tsx')
const data=JSON.parse(fs.readFileSync(process.argv[2],'utf8'))
const main=[], layer=[]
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
async function api(q,url){
 assert.equal(url,'/api/studio/reopen')
 assert.equal(q.op,'layout66')
 if(q.action==='open'){
  if(q.archive!==data['4L'].project.archive)throw Error('ROUTE_BLOCKED')
  return data[q.boards]
 }
 const mode=q.before===null?'2L':'4L'
 assert.equal(q.boards,100)
 if(q.before)assert.equal(q.before,data['2L'].project.archive)
 assert.equal(q.text,mode==='2L'?'优化双层布局':'改为四层板')
 const view=data['preview'+mode]
 if(q.action==='preview')return view
 assert.equal(q.ticket,view.ticket)
 return data[mode]
}
let saved
const root=()=>hooks(main,()=>Active60({api,route:true,save:(name,blob)=>{saved={name,blob}}}))
async function click(label){
 const el=find(root(),label)
 assert(el&&!el.props.disabled,label)
 await el.props.onClick()
}
function check(s){assert(render(root()).includes(s),s)}
const qty=n=>find(root(),'布局套数').props.onChange({target:{value:String(n)}})
async function test(){
 await click('预览布局');check('218.51')
 qty(99);assert(!find(root(),'确认生成布局'));qty(100)
 for(const key of ['2L','4L']){
  await click('预览布局');await click('确认生成布局')
  check(data[key].project.file)
  await click('导出设计记录')
  assert.deepEqual(JSON.parse(await saved.blob.text()),data[key].receipt)
  await click('导出布局工程')
  assert.equal(Buffer.from(await saved.blob.arrayBuffer()).toString('base64'),data[key].project.archive)
 }
 const {Inspect75}=req('./src/studio/Inspect75.tsx')
 const overview=()=>hooks(view,()=>Inspect75(find(root(),Inspect75).props))
 const view=[]
 find(overview(),'PCB').props.onClick()
 const props=find(overview(),RouteBoard).props
 const board=()=>hooks(layer,()=>RouteBoard(props))
 for(const [i,net,tracks] of [[1,'GND',33],[2,'GND',8],[3,'V33',4],[4,'GND',0]]){
  const btn=board().props.children[0].props.children[1][i-1]
  btn.props.onClick()
  const state=board(),g=state.props.children[2].props.geometry
  const id=props.routes.stack[i-1].id
  assert(g.lines.every(row=>row[6]===id&&(id===1||row[5]===net)))
  assert.equal(g.lines.length,tracks)
  assert.equal(g.vias.length,8)
  assert.equal(g.pads.length,id===1?28:0)
  assert(render(state).includes(net+' 铺铜区'))
 }
 await click('撤销');check('CP66_MCU_2L.epro2');await click('重做');check('213.74')
 const open=file=>find(root(),'重开 CP66').props.onChange({target:{files:[file]}})
 await open(saved.blob)
 qty(200);await click('重新核价');check('14.7400')
 await open(new Blob(['x']));check('校验失败');check('CP66_MCU_4L.epro2')
 console.log('MATCH React | preview, 2L/4L, per-layer traces and pads, receipts, history, reopen, reprice, invalid input')
}
test().catch(e=>{console.error(e);process.exitCode=1})
