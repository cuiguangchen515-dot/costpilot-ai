const fs=require('node:fs'),{solve}=require('../stage4/run.cjs')
const dir=process.argv[3];fs.mkdirSync(dir,{recursive:true})
for(const b of JSON.parse(fs.readFileSync(process.argv[2]))){
 const r=solve(b)
 console.log(b.name,r.status,r.winner,r.spread,r.runs.map(x=>x.trial?.routed),r.runs.map(x=>x.issues.join(',')))
 fs.writeFileSync(dir+'/'+b.name+'.json',JSON.stringify(r,null,2))
}
