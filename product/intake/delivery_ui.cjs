// Exercise the real TSX against the package responses. No browser or network required.
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict')
const req=require('node:module').createRequire(path.resolve(__dirname,'../../frontend/package.json'))
const React=req('react'),ts=req('typescript'),render=req('react-dom/server').renderToStaticMarkup
require.extensions['.css']=()=>{}
require.extensions['.tsx']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{
 fileName:f,compilerOptions:{jsx:ts.JsxEmit.ReactJSX,target:ts.ScriptTarget.ES2020,module:ts.ModuleKind.CommonJS}
}).outputText,f)
const {Delivery}=req('./src/studio/Delivery.tsx')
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
 tree=Delivery({save:(name,blob)=>saved.push({name,blob}),plan,blocked})
 return render(tree)
}
function find(match,el=tree){
 if(!el?.props)return
 if(match(el.props,el.type))return el.props
 for(const x of React.Children.toArray(el.props.children)){const got=find(match,x);if(got)return got}
}
const button=label=>find((p,t)=>t==='button'&&p.children===label)
async function run(){
 const make='检查并生成评审包'
 const pick=(key,file)=>find(p=>p['aria-label']===key).onChange({target:{files:[file]}})
 draw(true);assert(button(make).disabled)
 draw()
 pick('嘉立创另存工程',new File(['abc'],'test.epro2'))
 draw()
 await button(make).onClick()
 assert(draw().includes('成对选择'))
 find(p=>p['aria-label']==='移除嘉立创另存工程').onClick()
 draw()
 pick('上一版方案',new File([JSON.stringify(steps[0][0].previous)],'before.plan.json'))
 draw()
 await button(make).onClick()
 const page=draw()
 assert(page.includes('BZ1')&&page.includes('未完成')&&page.includes('待补证'))
 button('下载评审包').onClick()
 assert(saved[0].name.endsWith('.zip'))
 assert.equal(Buffer.from(await saved[0].blob.arrayBuffer()).toString('base64'),steps[0][0].verify)
 pick('复核评审包',saved[0].blob)
 await new Promise(done=>setTimeout(done,80))
 assert(draw().includes('回读一致'))
 for(const name of ['tampered.zip','broken.zip']){
  const wrong=new File([Buffer.from(steps[0][0].verify,'base64')],name)
  pick('复核评审包',wrong)
  assert(!draw().includes('本地检查通过'))
  await new Promise(done=>setTimeout(done,80))
  const failed=draw()
  assert(failed.includes('复核未通过 · '+name)&&!failed.includes('本地检查通过')&&!failed.includes('回读一致'))
  button('重新下载本机原包').onClick()
  assert(draw().includes('复核未通过'))
  assert.deepEqual(await saved.at(-1).blob.arrayBuffer(),await saved[0].blob.arrayBuffer())
 }
 pick('复核评审包',saved[0].blob)
 await new Promise(done=>setTimeout(done,80))
 const ok=draw()
 assert(ok.includes('本地检查通过')&&ok.includes('回读一致')&&!ok.includes('复核未通过'))
 find(p=>p['aria-label']==='移除上一版方案').onClick()
 draw();assert(!button('下载评审包'))
 assert.equal(steps.length,0)
 assert.deepEqual(failures,[])
 console.log('Delivery UI MATCH | block / pair / compare / pending / download / verify / reject BOM and broken ZIP / safe download / recover / reset')
}
run().catch(e=>{console.error(e,failures);process.exitCode=1})
