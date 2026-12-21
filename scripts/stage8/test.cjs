const path=require('node:path'),assert=require('node:assert/strict')
const dir=path.resolve(__dirname,'../../frontend'),pkg=require('node:module').createRequire(path.join(dir,'package.json'))
const code=pkg('esbuild').buildSync({entryPoints:[path.join(dir,'src/stage8/engine.ts')],bundle:true,write:false,format:'cjs'}).outputFiles[0].text
const mod={exports:{}};new Function('module',code)(mod)
const {cases,tiers,names,compare,decision,defaults,demoOffers,priceKey}=mod.exports
for(const k of Object.keys(names)){
 const parts=cases.find(c=>c.case===k&&c.tier==='guard').board.parts
 const start=defaults(),q={...start,...demoOffers(parts),wire:true,objective:'price'}
 const run=x=>compare(k,{...q,...x})
 const a=run({})
 console.log(k,a.rows.map(r=>r.cost/10000),a.rows.map(r=>r.area))
 assert.equal(a.winner,'direct')
 assert.equal(run({wire:false}).winner,'standard')
 assert.equal(run({objective:'balanced'}).winner,'standard')
 assert.equal(run({tv:true}).winner,'guard')
 assert.equal(run({limit:'1'}).feasible,0)
 assert.equal(run({fees:{direct:'99',standard:'0',guard:'1'},includeExtras:true}).winner,'standard')
 assert.equal(run({includeExtras:true}).winner,null)
 assert.equal(run({budget:'0'}).feasible,0)
 assert.equal(run({budget:(a.rows[0].cost/10000).toString()}).feasible,1)
 assert.equal(decision(k,start,'direct').status,'BLOCKED')
 assert.equal(decision(k,start,'standard').status,'QUOTE_INCOMPLETE')
 assert.equal(decision(k,q,'guard').release,false)
 const prices={...q.prices};delete prices[priceKey(parts.find(p=>p.ref==='TVS1'))]
 assert.equal(run({prices}).winner,null)
 assert.equal(run({prices,budget:'1000'}).winner,null)
 for(const v of [{limit:'0'},{count:'0'},{count:'10000'},{count:'1.5'},{budget:'-1'},{budget:'3.12345'}])assert.throws(()=>run(v))
 const key=priceKey(parts[0])
 const z=run({prices:{...q.prices,[key]:['','0.1']},rules:{[key]:{B:{min:'31',pack:'10',fee:'0.05'}}}})
 const row=z.rows[2].quote.rows.find(r=>r.supplier===key)
 assert.equal(row.buy,40);assert.equal(row.cost,40500)
}
console.log('PASS six families, price, packing, constraints, incomplete prices and invalid values')
