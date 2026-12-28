// Local component test with fixed dispatcher exports. No browser or HTTP.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path')
const req=require('node:module').createRequire(path.resolve(__dirname,'../../frontend/package.json'))
const ts=req('typescript'),React=req('react'),render=req('react-dom/server').renderToStaticMarkup
require.extensions['.tsx']=(m,file)=>{
 const code=ts.transpileModule(fs.readFileSync(file,'utf8'),{fileName:file,compilerOptions:{
  target:ts.ScriptTarget.ES2020,jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.CommonJS}}).outputText
 m._compile(code,file)
}
require.extensions['.css']=()=>{}
const {Parts69}=req('./src/studio/Parts69.tsx')
const read=f=>fs.readFileSync(path.join(process.argv[2],f))
const archive=read('led.epro2').toString('base64'),saved=JSON.parse(read('led.json'))
const state=[],outputs=[]
async function api(body,endpoint){
 assert.equal(endpoint,'/api/studio/reopen')
 assert.equal(body.op,'compare78')
 assert.equal(body.archive,archive)
 assert.equal(body.boards,100)
 const old=JSON.parse(body.saved)
 if(old.report.sha256!==saved.report.sha256)throw Error('REPORT_PROJECT')
 return {status:'MATCHED',release:false,...saved}
}
function view(){
 const hook=React.useState
 let n=0
 React.useState=value=>{
  const i=n++
  if(i>=state.length)state.push(value)
  return [state[i],next=>{state[i]=next}]
 }
 try{return Parts69({family:'CP63',archive,sha:saved.report.sha256,boards:100,api,
   save:(name,blob)=>outputs.push(blob)})}finally{React.useState=hook}
}
function find(node,match){
 if(!node?.props)return
 if(match(node.props))return node.props
 for(const child of React.Children.toArray(node.props.children)){
  const result=find(child,match)
  if(result)return result
 }
}
async function load(file){
 const input=find(view(),p=>p['aria-label']==='对照上次核价报告')
 const target={files:[new Blob([read(file)])],value:file}
 await input.onChange({target})
 assert.equal(target.value,'')
}
async function test(){
 assert(!render(view()).includes('复算一致'))
 await load('led.json')
 const html=render(view())
 for(const s of ['复算一致','当前为报告所选方案','32.8300 USD','需单独验证'])assert(html.includes(s),s)
 find(view(),p=>p.children==='导出核价报告').onClick()
 assert.deepEqual(JSON.parse(await outputs[0].text()),saved)
 await load('adc.json')
 const error=render(view())
 assert(error.includes('工程文件不匹配')&&!error.includes('复算一致')&&error.includes('32.8300 USD'))
 await load('led.json')
 assert(!render(view()).includes('工程文件不匹配'))
 find(view(),p=>p['aria-pressed']===false).onClick()
 assert(render(view()).includes('当前已切换方案'))
 console.log('S78 COMPONENT MATCH | compare, selection, re-export, wrong file, recovery | no browser')
}
test().catch(e=>{console.error(e);process.exitCode=1})
