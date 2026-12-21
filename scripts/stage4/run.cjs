const path=require('node:path'),fs=require('node:fs')
const dir=path.resolve(__dirname,'../../frontend')
const pkg=require('node:module').createRequire(path.join(dir,'package.json'))
const code=pkg('esbuild').buildSync({stdin:{contents:"export * from './src/pcb/solve';export * from './src/pcb/model';export * from './src/pcb/probe'",resolveDir:dir},bundle:true,write:false,format:'cjs'})
const mod={exports:{}}
new Function('module',code.outputFiles[0].text)(mod)
const cases=require('../../frontend/src/pcb/cases.json')
module.exports={...mod.exports,cases}
if(require.main===module){
 const out=process.argv[2];if(out)fs.mkdirSync(out,{recursive:true})
 for(const b of cases){
  const t=Date.now(),r=mod.exports.solve(b)
  console.log(b.name,r.status,r.winner,r.spread,Date.now()-t)
  for(const a of [r.original,...r.runs])console.log(a.seed,a.hpwl,a.score,a.trial?.routed,a.trial?.total,a.trial?.vias,a.issues,a.links.map(v=>v.mm))
  if(out)fs.writeFileSync(path.join(out,b.name+'.json'),JSON.stringify(r,null,2))
 }
}
