// Exercise the real TSX against the package responses. No browser or network required.
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict')
const req=require('node:module').createRequire(path.resolve(__dirname,'../../frontend/package.json'))
const React=req('react'),ts=req('typescript'),render=req('react-dom/server').renderToStaticMarkup
require.extensions['.css']=()=>{}
require.extensions['.tsx']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{
 fileName:f,compilerOptions:{jsx:ts.JsxEmit.ReactJSX,target:ts.ScriptTarget.ES2020,module:ts.ModuleKind.CommonJS}
}).outputText,f)
const {Schematic}=req('./src/studio/Schematic.tsx')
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
 tree=Schematic({save:(name,blob)=>saved.push({name,blob}),plan,blocked})
 return render(tree)
}
function find(match,el=tree){
 if(!el?.props)return
 if(match(el.props,el.type))return el.props
 for(const x of React.Children.toArray(el.props.children)){const got=find(match,x);if(got)return got}
}
const button=label=>find((p,t)=>t==='button'&&p.children===label)
async function run(){
 draw(true);assert(button('生成原理图').disabled)
 draw()
 await button('生成原理图').onClick()
 let html=draw()
 assert(html.includes('ESP32-S3-WROOM-1')&&html.includes('AHT20')&&html.includes('79 个连接端点'))
 find(p=>p['aria-label']==='高亮网络').onChange({target:{value:'SDA'}})
 html=draw()
 assert(html.includes('GCT_USB4125_6_SH')&&html.includes('122 个焊盘')&&html.includes('32 脚'))
 assert(html.includes('U1.4')&&html.includes('U3.4'))
 button('放大').onClick();assert(draw().includes('125%'))
 button('下载 .epro2').onClick()
 button('下载网络清单').onClick()
 assert(saved[0].name.endsWith('.epro2'))
 const s=JSON.parse(await saved[1].blob.text())
 const data=Buffer.from(await saved[0].blob.arrayBuffer())
 assert.equal(s.sha256,require('node:crypto').createHash('sha256').update(data).digest('hex'))
 async function verify(blob){
  find(p=>p['aria-label']==='复核本地工程').onChange({target:{files:[blob]}})
  await new Promise(done=>setTimeout(done,25))
  return draw()
 }
 assert((await verify(saved[0].blob)).includes('文件字节一致'))
 assert((await verify(new Blob(['foo']))).includes('无法确认'))
 assert.equal(steps.length,0)
 assert.deepEqual(failures,[])
 console.log('SCHEMATIC UI MATCH | block / preview / zoom / focus / two downloads / reopen / reject')
}
run().catch(e=>{console.error(e,failures);process.exitCode=1})
