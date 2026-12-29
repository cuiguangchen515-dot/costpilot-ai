// Test the real React component and packaged Python handler with no browser or model transport.
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict')
const req=require('node:module').createRequire(path.resolve(__dirname,'../../frontend/package.json'))
const React=req('react'),ts=req('typescript'),render=req('react-dom/server').renderToStaticMarkup
const root=path.resolve(process.argv[2])
const {spawnSync}=require('node:child_process')
require.extensions['.css']=()=>{}
require.extensions['.tsx']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{
 fileName:f,compilerOptions:{jsx:ts.JsxEmit.ReactJSX,target:ts.ScriptTarget.ES2020,module:ts.ModuleKind.CommonJS}
}).outputText,f)
const {Intake}=req('./src/studio/Intake.tsx')
const state=[],downloads=[],operations=[]
let index=0,changes=0,tasks=[],tree
React.useState=initial=>{
 const key=index++
 if(!(key in state))state[key]=typeof initial==='function'?initial():initial
 return [state[key],next=>{
   const v=typeof next==='function'?next(state[key]):next
   if(!Object.is(state[key],v)){state[key]=v;changes++}
 }]
}
React.useRef=v=>React.useState(()=>({current:v}))[0]
React.useEffect=(fn,deps)=>{
 const k=index++,prev=state[k]
 if(!prev||deps.some((v,i)=>v!==prev.deps[i])){
   if(prev?.stop)prev.stop()
   state[k]={deps};tasks.push(()=>{state[k].stop=fn()})
 }
}
const timers=new Set()
global.setTimeout=fn=>{timers.add(fn);return fn}
global.clearTimeout=fn=>timers.delete(fn)
global.window={confirm:()=>true,addEventListener(){},removeEventListener(){}}
global.FileReader=class{readAsDataURL(f){this.result='data:;base64,'+f.body.toString('base64');this.onload()}}
global.fetch=async (pathURL,init)=>{
 assert.equal(pathURL,'/api/intake')
 const op=JSON.parse(init.body).op
 assert.notEqual(op,'assist')
 operations.push(op)
 if(process.argv[3]==='--pipe'){
   fs.writeSync(1,'RPC '+init.body+'\n')
   let buf='',read=Buffer.alloc(8192)
   while(!buf.endsWith('\n')){
     let n=fs.readSync(0,read,0,read.length,null);if(!n)throw Error('backend closed')
     buf+=read.toString('ascii',0,n)
   }
   return {ok:true,json:async()=>JSON.parse(buf)}
 }
 const r=spawnSync('python',['-I','-S','-B','-X','utf8','-c',
   "import sys,json;sys.path.insert(0,sys.argv[1]);import intake;print(json.dumps(intake.handle(sys.stdin.buffer.read())))",
   path.join(root,'brain')],{input:init.body,encoding:'utf8'})
 assert.equal(r.status,0,r.stderr)
 return {ok:true,json:async()=>JSON.parse(r.stdout)}
}
function find(match,el=tree){
 if(!el?.props)return
 if(match(el.props,el.type))return el.props
 for(const x of React.Children.toArray(el.props.children)){const got=find(match,x);if(got)return got}
}
function button(label){
 const b=find((p,t)=>t==='button'&&React.Children.toArray(p.children).join('').startsWith(label))
 assert(b,label)
 return b
}
const field=k=>find(p=>p.id==='ci-'+k)
const box=()=>find(p=>p.type==='checkbox')
const save=(name,blob)=>downloads.push({name,blob})
async function settle(){
 for(let i=0;i<20;i++){
  index=0;changes=0;tree=Intake({save})
  for(const t of tasks)t()
  tasks=[]
  for(const f of [...timers]){timers.delete(f);f()}
  await new Promise(resolve=>setImmediate(resolve))
  if(!changes)return render(tree)
 }
 throw Error('render loop')
}
async function click(label){
 const b=button(label);assert(!b.disabled,label)
 await b.onClick()
 return settle()
}
async function test(){
 assert((await settle()).includes('项目需求书'))
 assert(button('确认并导出').disabled)
 await click('填入示例')
 assert.equal(field('budget').value,'35 CNY / 块')
 assert.equal(field('input').value,'5 V')
 assert(!box().disabled)
 await click('新建')
 find(p=>p.placeholder==='例如 温室数据采集板').onChange({target:{value:'测试客户'}})
 await settle()
 const files=fs.readdirSync(path.join(root,'examples')).map(name=>({name,body:fs.readFileSync(path.join(root,'examples',name))}))
 find(p=>p['aria-label']==='添加资料').onChange({target:{files}})
 const result=await settle()
 assert(result.includes('2 项待答'),result.slice(0,500))
 assert(box().disabled)
 await click('采用 5 V')
 await click('采用 50 × 40 mm')
 assert(!box().disabled)
 const refs=await click('物料与手册')
 assert(refs.includes('ESP32-S3')&&refs.includes('Absolute maximum'))
 await click('设计参数')
 await click('保存项目')
 const snapshot=await downloads[0].blob.text()
 await click('新建')
 find(p=>p['aria-label']==='打开需求快照').onChange({target:{files:[{text:async()=>snapshot}]}})
 await settle()
 assert.equal(field('input').value,'5 V')
 assert(!box().checked)
 box().onChange({target:{checked:true}})
 await settle()
 await click('确认并导出')
 assert.equal(JSON.parse(await downloads[1].blob.text()).normalized.quantity,100)
 await click('下载文字版')
 assert((await downloads[2].blob.text()).includes('测试客户  ·  项目需求确认单'))
 field('quantity').onChange({target:{value:'0'}})
 await settle()
 assert(button('确认并导出').disabled)
 assert(!box().checked)
 await click('DeepSeek')
 assert(button('发送一次').disabled)
 console.log('INTAKE UI MATCH | component + packaged handler |',operations.length,'calls |',downloads.map(x=>x.name))
}
test().catch(e=>{console.error(e);process.exitCode=1})
