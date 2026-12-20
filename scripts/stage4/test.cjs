const assert=require('node:assert/strict')
const {cases,solve,validate,conflicts,initial}=require('./run.cjs')
const archive=require('../../frontend/src/pcb/verified.json')
for(const b of cases){
 const result=solve(b)
 assert.deepEqual(JSON.parse(JSON.stringify(result)),archive.find(q=>q.stats.name===b.name).plan)
 assert.equal(result.status,'TRIAL_READY')
 assert.equal(result.runs.length,3)
 assert.ok(result.spread<=.15)
 for(const c of result.runs){
   assert.deepEqual(conflicts(b,c.layout),[])
   assert.equal(c.trial.total,c.trial.routed)
   for(const p of b.parts.filter(p=>p.locked))assert.deepEqual(c.layout[p.ref],p.pose)
 }
 const fixed=b.parts.find(p=>p.locked)
 const l=initial(b);l[fixed.ref].x+=1;assert(conflicts(b,l).length)
 const bad=solve({...b,keepouts:[{x:fixed.pose.x,y:fixed.pose.y,w:3,h:3}]})
 assert.equal(bad.status,'BLOCKED');assert.equal(bad.handoff,null)
 for(const [mutate,code] of [
   [o=>o.parts[0].pose.angle=45,/POSE/],
   [o=>o.parts[1].ref=o.parts[0].ref,/DUPLICATE/],
   [o=>o.parts[0].pads[0].w=0,/PAD_ENVELOPE/],
   [o=>o.parts[0].pads[0].net='',/PIN/],
   [o=>o.parts[0].pads[1].id=o.parts[0].pads[0].id,/PIN/],
   [o=>o.width=Infinity,/BOARD_SIZE/],
   [o=>o.links=[['U1.1','FAKE.8']],/LINK_NET/],
   [o=>o.keepouts=[{x:0,y:0,w:1,h:1}],/KEEPOUT/]
 ]){
   const copy=structuredClone(b);mutate(copy);assert.throws(()=>validate(copy),code)
 }
 console.log(b.name,'OK replay, stable, fixed, complete, collision blocked, 8 invalid inputs rejected')
}
assert.deepEqual(archive[2].plan,archive[3].plan)
