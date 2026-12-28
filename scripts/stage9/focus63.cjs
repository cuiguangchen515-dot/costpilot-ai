// Offline React component regression. Does not replace visual browser acceptance.
'use strict'
const fs = require('node:fs'), path = require('node:path'), assert = require('node:assert/strict')
const base = path.resolve(__dirname, '../../frontend')
const req = require('node:module').createRequire(path.join(base,'package.json'))
const ts = req('typescript'), React = req('react')
const {renderToStaticMarkup: render} = req('react-dom/server')
const src = path.join(base, 'src/studio/Board.tsx')
const compiled = ts.transpileModule(fs.readFileSync(src,'utf8'),{compilerOptions:{
    module:ts.ModuleKind.CommonJS, jsx:ts.JsxEmit.ReactJSX, target:ts.ScriptTarget.ES2020
}}).outputText
const mod = {}
new Function('require','exports',compiled)(req,mod)
const {Board}=mod
const g = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'))
assert.deepEqual([g.pads.length,g.lines.length,g.vias.length],[28,46,8])
const targets = {LED_IO:['R3.2','U1.3'],LED_A:['D1.2','R3.1'],SWIO:['J3.1','U1.7'],
                 SCL:['J4.1','R1.2','U1.6'],SDA:['J4.2','R2.1','U1.5']}
let focus=''
function draw(){
  const original=React.useState
  React.useState=()=>[focus,v=>{focus=v}]
  try{return Board({geometry:g,width:42,height:29})}
  finally{React.useState=original}
}
const picker=tree=>tree.props.children[0].props.children[1]
const results={},seen=new Set()
for(const name of [...Object.keys(targets),'']){
  const control=picker(draw())
  assert.equal(control.props['aria-label'],'高亮网络')
  assert.ok(render(control).includes(name?('>'+name+'</option>'):'>全部网络</option>'))
  control.props.onChange({target:{value:name}})
  const tree=draw()
  assert.equal(picker(tree).props.value,name)
  const svg=tree.props.children[1]
  const [,lines,vias,pads]=svg.props.children
  for(const [items,rows,idx,dim] of [[lines,g.lines,5,.12],[vias,g.vias,3,.12],[pads,g.pads,1,.15]]){
    assert.deepEqual(items.map(e=>e.props.opacity),rows.map(r=>!name||r[idx]===name?1:dim))
  }
  const lit=e=>e.props.opacity===1
  const ids=pads.filter(lit).map(e=>e.key).sort()
  if(name)assert.deepEqual(ids,targets[name])
  else assert.equal(ids.length,28)
  seen.add(render(svg))
  results[name||'ALL']={pads:ids,tracks:lines.filter(lit).length,vias:vias.filter(lit).length}
}
assert.equal(seen.size,6)
console.log(JSON.stringify(results))
