// Test the real React component with recorded Python responses with no browser or model transport.
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict')
const req=require('node:module').createRequire(path.resolve(__dirname,'../../frontend/package.json'))
const React=req('react'),ts=req('typescript'),render=req('react-dom/server').renderToStaticMarkup
const root=path.resolve(process.argv[2])
const steps=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),failures=[];let incoming
require.extensions['.css']=()=>{}
require.extensions['.tsx']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{
 fileName:f,compilerOptions:{jsx:ts.JsxEmit.ReactJSX,target:ts.ScriptTarget.ES2020,module:ts.ModuleKind.CommonJS}
}).outputText,f)
const {Planner}=req('./src/studio/Planner.tsx')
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
 const [expected,data]=steps.shift()
 try{assert.deepEqual(JSON.parse(init.body),expected)}catch(e){failures.push(e.message.slice(0,240));throw e}
 return {ok:true,json:async()=>data}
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
  index=0;changes=0;tree=Planner({save,incoming,back:()=>{}})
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
 assert((await settle()).includes('先确认资料'))
 const designFile=JSON.stringify(steps[0][0].design)
 find(p=>p['aria-label']==='导入设计或方案').onChange({target:{files:[{name:'greenhouse.design.json',text:async()=>designFile}]}})
 let html=await settle()
 assert(html.includes('温室采集板')&&html.includes('34.11')&&html.includes('高可靠性优先'))
 let directPrompts=0
 window.confirm=()=>{directPrompts++;return false}
 for(let n=0;n<2;n++){
   const body=steps[0][0]
   const data=JSON.stringify(body.saved||body.design)
   find(p=>p['aria-label']==='导入设计或方案').onChange({target:{files:[{name:'swap.json',text:async()=>data}]}})
   html=await settle()
   assert(html.includes(n===0?'200 套':'100 套'))
 }
 assert.equal(directPrompts,0)
 assert((await click('物料与成本')).includes('AHT20'))
 assert((await click('引脚与连接')).includes('GPIO5'))
 const edit=async value=>{
    find(p=>p['aria-label']==='方案修改').onChange({target:{value}})
    await settle()
    return click('修改并复算')
 }
 html=await edit('数量改为 200 套，增加蜂鸣器，切换到低成本方案')
 assert(html.includes('30.06')&&html.includes('200 套'))
 html=await edit('SDA 改到 GPIO5')
 assert(html.includes('同时分给')&&html.includes('阻断'))
 html=await click('撤销')
 assert(!html.includes('同时分给'))
 assert((await edit('无法解析的操作')).includes('仍显示上一次成功的方案'))
 html=await click('保存方案')
 assert(html.includes('已请求下载')&&!html.includes('仍显示上一次成功的方案'))
 assert(downloads[0].name.endsWith('.plan.json'))
 const s=await downloads[0].blob.text()
 assert.equal(JSON.parse(s).state.qty,200)
 let prompts=0,approve=true
 window.confirm=()=>{prompts++;return approve}
 const load=async text=>{
    find(p=>p['aria-label']==='导入设计或方案').onChange({target:{files:[{name:'reopen-test.json',text:async()=>text}]}})
    return settle()
 }
 html=await load(s)
 assert.equal(prompts,1) // pending invalid text must not be silently discarded
 prompts=0
 assert((await click('PCB 布局布线')).includes('自动布局并布线'))
 await click('方案架构')
 assert(html.includes('200 套')&&html.includes('已重开并复算 reopen-test.json')&&html.includes('1 次修改'))
 await click('物料与成本')
 await click('下载 BOM')
 assert((await downloads[1].blob.text()).includes('蜂鸣器'))
 html=await load(JSON.stringify(steps[0][0].design))
 assert.equal(prompts,0)
 assert(html.includes('机械臂控制板')&&html.includes('仅可保存草案'))
 assert((await click('检查结果')).includes('六轴'))
 const high=find(p=>Array.isArray(p.children)&&p.children[0]?.props?.children?.[0]?.props?.children==='高可靠性优先')
 assert(high)
 high.onClick()
 await settle()
 approve=false
 html=await load(JSON.stringify(steps[0][0].design))
 assert.equal(prompts,1)
 assert(html.includes('已取消打开')&&html.includes('机械臂控制板')&&!html.includes('水质监测板'))
 approve=true
 html=await load(JSON.stringify(steps[0][0].design))
 assert.equal(prompts,2)
 assert(html.includes('水质监测板')&&html.includes('2 项未计')&&html.includes('ZQ-UNK-9000'))
 assert((await click('检查结果')).includes('未计入电源负载'))
 await click('物料与成本')
 await click('下载 BOM')
 const csv=await downloads[2].blob.text()
 assert(csv.includes('"ZQ-UNK-9000"')&&csv.includes('"待定","待定","",""'))
 // Reproduce the two review files with pending, unapplied input.
 const [balanced,low]=steps.map(([req])=>req.saved)
 assert.equal(balanced.digest.slice(0,12).toUpperCase(),'22EFF4A13F38')
 assert.equal(low.digest.slice(0,12).toUpperCase(),'34A05C1A1A5E')
 await load(JSON.stringify(balanced))
 prompts=0
 find(p=>p['aria-label']==='方案修改').onChange({target:{value:'未应用的修改'}})
 await settle()
 for(const [accept,expected] of [[false,balanced],[true,low]]){
   approve=accept
   const target='CP_PCB_R1_34A05C1A1A5E.plan.json'
   find(p=>p['aria-label']==='导入设计或方案').onChange({target:{files:[{name:target,text:async()=>JSON.stringify(low)}]}})
   html=await settle()
   assert(html.includes((accept?'已重开并复算 ':'已取消打开 ')+target))
   assert(html.includes(expected.digest.slice(0,8)))
   await click('保存方案')
   const out=downloads.at(-1)
   const actual=JSON.parse(await out.blob.text())
   assert.deepEqual(actual,expected)
   assert(out.name.endsWith('_'+actual.selected+'_'+actual.digest.slice(0,12).toUpperCase()+'.plan.json'))
   console.log(accept?'CONFIRM':'CANCEL',out.name,actual.selected,actual.history.length,actual.digest)
 }
 assert.equal(prompts,2)
 assert.equal(steps.length,0)
 assert.deepEqual(failures,[])
 console.log('PLANNER UI MATCH | 13 recorded API exchanges, conflict, undo, invalid command, plan reload, CSV and tier switch')
}
test().catch(e=>{console.error(e,failures);process.exitCode=1})
