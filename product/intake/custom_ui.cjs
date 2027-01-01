// Exercise the real TSX against the package responses. No browser or network required.
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict')
const req=require('node:module').createRequire(path.resolve(__dirname,'../../frontend/package.json'))
const React=req('react'),ts=req('typescript'),render=req('react-dom/server').renderToStaticMarkup
require.extensions['.tsx']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{
 fileName:f,compilerOptions:{jsx:ts.JsxEmit.ReactJSX,target:ts.ScriptTarget.ES2020,module:ts.ModuleKind.CommonJS}
}).outputText,f)
require.extensions['.css']=()=>{}
const {CustomBoard}=req('./src/studio/CustomBoard.tsx')
const steps=JSON.parse(fs.readFileSync(process.argv[2],'utf8'))
const plan=steps[0][0].saved
const saved=[],state=[],failures=[]
let index=0,tree
React.useState=initial=>{
 const key=index++
 if(!(key in state))state[key]=initial
 return [state[key],v=>{state[key]=v}]
}
global.fetch=async(url,init)=>{
 try{
   const [expected,data]=steps.shift()
   assert.equal(url,'/api/intake')
   assert.equal(init.headers['X-CostPilot'],'s9')
   assert.deepEqual(JSON.parse(init.body),expected)
   return {ok:true,json:async()=>data}
 }catch(e){failures.push(e.message.slice(0,120));throw e}
}
function draw(blocked=false){
 index=0
 tree=CustomBoard({save:(name,blob)=>saved.push({name,blob}),plan,blocked})
 return render(tree)
}
function find(match,el=tree){
 if(!el?.props)return
 if(match(el.props,el.type))return el.props
 for(const x of React.Children.toArray(el.props.children)){const got=find(match,x);if(got)return got}
}
const button=label=>find((p,t)=>t==='button'&&p.children===label)
async function run(){
 draw()
 await button('RC 滤波').onClick()
 assert(draw().includes('HDR2'))
 await button('生成原理图与 PCB').onClick()
 assert(draw().includes('PCB 布局布线预览'))
 find(p=>p['aria-label']==='高亮网络').onChange({target:{value:'OUT'}})
 button('原理图').onClick()
 let html=draw()
 assert(html.includes('网表原理图')&&html.includes('R1.2'))
 button('导出与复核').onClick()
 draw()
 button('下载嘉立创工程').onClick()
 button('下载评审包').onClick()
 assert(saved[0].name.endsWith('.epro2')&&saved[1].name.endsWith('.zip'))
 find(p=>p['aria-label']==='复核本次原包').onChange({target:{files:[saved[1].blob]}})
 await new Promise(done=>setTimeout(done,100))
 assert(draw().includes('回读一致'))
 find(p=>p['aria-label']==='跨环境比对内容').onChange({target:{files:[saved[1].blob]}})
 await new Promise(done=>setTimeout(done,100))
 assert(draw().includes('工程内容一致'))
 find(p=>p['aria-label']==='width').onChange({target:{value:'46'}})
 assert(!draw().includes('下载评审包'))
 await button('生成原理图与 PCB').onClick()
 assert(draw().includes('-2 -2 50 26'))
 button('现货核价').onClick()
 draw()
 const {Stock}=req('./src/studio/Stock.tsx')
 const props=find((p,t)=>t===Stock)
 index=100
 const session=Stock(props)
 assert.notEqual(session.key,Stock({...props,input:{...props.input,spec:{...props.input.spec,qty:333}}}).key)
 tree=session.type(session.props)
 await button('下载逐位号询价表').onClick()
 assert.equal(JSON.parse(await saved[2].blob.text()).options.length,3)
 index=0
 draw()
 button('PCB').onClick()
 assert(draw().includes('未覆盖电气模型'))
 const panel=React.Children.toArray(tree.props.children).find(el=>el.props?.className==='pl-panel br')
 const detail=React.Children.toArray(panel.props.children).find(el=>el.props?.checks)
 tree=detail.type(detail.props)
 button('下载联合检查报告').onClick()
 const report=JSON.parse(await saved[3].blob.text())
 assert.equal(report.catalog.total,4)
 assert.equal(report.simulation.status,'NO_MODEL')
 assert.equal(report.routing.remainingLabelConflicts,0)
 assert.equal(steps.length,0)
 assert.deepEqual(failures,[])
 console.log('CUSTOM UI MATCH | load / draw / cross probe / download / verify / invalidate / resize / stock')
}
run().catch(e=>{console.error(e,failures);process.exitCode=1})
