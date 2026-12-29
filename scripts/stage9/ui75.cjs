// Verify the same selected terminal across diagram and PCB.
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
 if(el.type==='button'&&React.Children.toArray(el.props.children).join('')===label)return el
 if(el.type===label||el.props['aria-label']===label||el.props.children===label)return el
 for(const v of React.Children.toArray(el.props.children)){
  const hit=find(v,label)
  if(hit)return hit
 }
}
const {Inspect75,changes75}=req('./src/studio/Inspect75.tsx')
const {Diagram}=req('./src/studio/Sheet18.tsx')
const {Board}=req('./src/studio/Board.tsx')
const {RouteBoard}=req('./src/studio/Routes66.tsx')
const data=JSON.parse(fs.readFileSync(process.argv[2],'utf8'))
let count=0
for(const k of ['2L','4L','ADC','LED','G2','G3']){
 const project=data[k],state=[],before=JSON.stringify(project)
 const view=()=>hooks(state,()=>Inspect75({project}))
 const click=t=>find(view(),t).props.onClick()
 const select=(t,value)=>find(view(),t).props.onChange({target:{value}})
 for(const row of project.rows){
  select('定位位号',row.ref)
  assert(render(view()).includes(row.supplier))
  for(const [id,n,x,y] of project.geometry.pads){
   if(!id.startsWith(row.ref+'.'))continue
   select('定位位号',row.ref)
   click(id+' · '+n)
   const sheet=render(view()),probe=find(view(),Diagram).props.probe
   assert.equal(probe.net,n)
   assert.equal(probe.pin,id)
   assert(sheet.includes('焊盘中心 ('+x+', '+y+') mm'))
   assert(sheet.includes('data-pin="'+id+'"'))
   assert(sheet.includes('data-net="'+n+'"'))
   click('8×');click('PCB')
   const pcb=render(view())
   assert(pcb.includes('iv75-canvas z8 iv75-pcb'))
   assert(pcb.includes('data-pin="'+id+'"'))
   assert.equal(find(view(),project.routes?RouteBoard:Board).props.probe.pin,id)
   click('原理图');click('复位')
   assert.equal(find(view(),Diagram).props.probe.net,'')
   assert.equal(find(view(),Diagram).props.probe.zoom,1)
   count++
  }
 }
 assert.equal(JSON.stringify(project),before)
}
assert.equal(count,220)
const changed=(a,b)=>changes75(data[a],data[b])
assert(changed('G2','G3').includes('R3 10k → 20k'))
assert(changed('G2','G3').includes('走线与过孔不变'))
assert(changed('ADC','LED').includes('U1.3 ADC_IN → LED_IO'))
assert(changed('LED','ADC').includes('新增 J5'))
assert(changed('2L','4L').includes('走线或过孔已变化'))
assert.deepEqual(changes75(data['4L'],{...data['4L'],quote:{boards:200}}),['100 → 200 套','工程文件字节一致'])
console.log('MATCH React S75 | 220 terminals | 6 boards | focus, zoom, reset, diff, no project mutation')
