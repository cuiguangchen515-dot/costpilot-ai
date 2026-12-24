// No browser or network. Invoke the React change handler with an in-memory File stub
// and replay real offline API responses produced by replay_muse33.py.
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict')
const base=path.resolve(__dirname,'../../frontend'),dir=path.resolve(process.argv[2])
const esbuild=require(path.join(base,'node_modules/esbuild'))
const temp=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'cp33check-'))
const bundle=path.join(temp,'unit.cjs')
esbuild.buildSync({stdin:{contents:`
import {Mixed33} from './src/studio/Mixed33'
import {renderToStaticMarkup} from 'react-dom/server'
export async function run(obj,bytes,approve){
 const React=require('react')
 const prior=React.useState
 const state=[]
 let i=0
 function draw(){
  i=0
  React.useState=init=>{
   let k=i++
   if(k>=state.length)state.push(init)
   return [state[k],v=>state[k]=v]
  }
  try{return Mixed33({api,online:false,save(){throw Error('unexpected download')}})}
  finally{React.useState=prior}
 }
 let calls=0
 async function api(body,endpoint){
  if(body.op!=='mix33_import'||endpoint!=='/api/studio/reopen'||body.archive!==bytes.toString('base64'))throw Error('request mismatch')
  calls++
  return obj
 }
 function input(el){
  if(!el||!el.props)return
  if(el.type==='input'&&el.props.accept==='.epro2')return el
  for(const x of React.Children.toArray(el.props.children)){
   let found=input(x)
   if(found)return found
  }
 }
 const before=draw()
 const fire=()=>input(draw()).props.onChange({target:{files:[{size:bytes.length,arrayBuffer:async()=>Uint8Array.from(bytes).buffer}]}})
 fire()
 await new Promise(done=>setImmediate(done))
 const rendered=renderToStaticMarkup(draw())
 const priorConfirm=global.confirm
 try{
   global.confirm=()=>approve
   fire()
   await new Promise(done=>setImmediate(done))
 }finally{global.confirm=priorConfirm}
 return {rendered,calls}
}`,loader:'tsx',resolveDir:base},bundle:true,platform:'node',format:'cjs',jsx:'automatic',loader:{'.css':'empty'},define:{'process.env.NODE_ENV':'"production"'},outfile:bundle})
const {run}=require(bundle)
fs.unlinkSync(bundle)
fs.rmdirSync(temp)
;(async()=>{
for(const k of ['trio','quad']){
 const data=JSON.parse(fs.readFileSync(path.join(dir,k+'_reopen.json'),'utf8'))
 const bytes=fs.readFileSync(path.join(dir,data.project.file))
 for(const approve of [false,true]){
   const {rendered,calls}=await run(data,bytes,approve)
   assert.equal(calls,approve?2:1)
   assert(rendered.includes(data.project.sha256)&&rendered.includes(data.project.file)&&rendered.includes('修改混合板 · V1'))
   assert(!rendered.includes('未识别指令'))
 }
 console.log(k,'file bytes, import event, render, cancel and accept MATCH (component only)')
}
})().catch(e=>{console.error(e.message);process.exitCode=1})
