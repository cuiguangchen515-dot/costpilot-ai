const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs')
async function run(){
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH,args:['--disable-gpu']})
 try{
 const p=await browser.newPage({viewport:{width:1280,height:970},acceptDownloads:true}),errors=[]
 p.on('pageerror',e=>{errors.push(e.message);console.log(e.message)})
 await p.goto(require('node:url').pathToFileURL(process.argv[2]).href)
 const btn=name=>p.getByRole('button',{name,exact:true})
 const data=async()=>{
   const got=p.waitForEvent('download');await btn('导出核验 JSON ↓').click()
   const dl=await got;return JSON.parse(fs.readFileSync(await dl.path(),'utf8'))
 }
 for(const [i,n] of ['3V3','1V8','555','555-4L'].entries()){
   await p.locator('.cp456 nav button').nth(i).click()
   await p.locator('.cp456-nets button').nth(1).click()
   assert((await p.locator('section p').nth(1).innerText()).includes('.'))
   await btn('全部').click()
   if(i===2&&process.argv[3])await p.screenshot({path:process.argv[3]})
   await btn('初始布局').click();assert.equal(await p.locator('svg line').count(),0)
   await btn('布线结果').click();assert(await p.locator('svg line').count()>0)
   await btn('重新计算').click()
   const status=p.getByRole('status')
   await p.waitForFunction(()=>document.querySelector('[role=status]').textContent.length>0,null,{timeout:120000})
   assert.match(await status.innerText(),/复算一致/)
   const d=await data();assert.equal(d.verified.stats.name,n);assert.equal(d.release,false)
   assert.equal(d.solve.status,'TRIAL_READY')
   await btn('模拟禁布冲突').click();await p.locator('.cp456-error').waitFor()
   const bad=await data();assert.equal(bad.solve.status,'BLOCKED');assert.equal(bad.verified,null);assert.equal(bad.solve.handoff,null)
   await btn('恢复样本').click()
   console.log(n,'OK recompute, highlight, export, conflict, recovery')
 }
 await p.setViewportSize({width:390,height:844});assert(await p.evaluate(()=>document.documentElement.scrollWidth<=390))
 assert.deepEqual(errors,[]);console.log('mobile width OK, page errors 0')
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
