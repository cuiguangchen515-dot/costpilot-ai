const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs')
async function run(){
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH,args:['--disable-gpu']})
 try{
 const p=await browser.newPage({viewport:{width:1280,height:950},acceptDownloads:true}),errors=[]
 p.on('pageerror',e=>errors.push(e.message))
 const url=process.argv[2]
 await p.goto(url.startsWith('http')?url:require('node:url').pathToFileURL(url).href)
 const btn=name=>p.getByRole('button',{name,exact:true})
 async function download(){
   const got=p.waitForEvent('download');await btn('导出当前核验 JSON ↓').click()
   const dl=await got;return JSON.parse(fs.readFileSync(await dl.path(),'utf8'))
 }
 for(const [i,n] of ['RC','LDO','TIMER','AMP','LED','MCU'].entries()){
    await p.locator('.s7 nav button').nth(i).click()
    let previous
    for(let k=0;k<2;k++){
      await p.locator('.cp456-bar button').nth(k).click()
      const d=await download()
      assert.equal(d.status,'OFFLINE_FIXTURES_MATCH');assert.equal(d.sample,n);assert.equal(d.variant,k);assert.equal(d.release,false)
      assert.equal(d.native,k?'NOT_RUN':'FILES_MATCH')
      if(k)assert.equal(d.nativeEvidence,null)
      else {
        assert.equal(d.nativeEvidence.fileCheck,'MATCH')
        assert.equal(d.nativeEvidence.nativeDRC,'UNKNOWN')
        assert.deepEqual(d.nativeEvidence.operatorReport.reportedDRC,[0,0])
        assert.equal(d.nativeEvidence.operatorReport.drcPanelCaptured,false)
      }
      assert.match(await p.locator('.s73-result').innerText(),k?/仅完成离线/:/文件核验一致/)
      if(k)assert.notDeepEqual(previous,d.request)
      previous=d.request
      if(i===5&&!k&&process.argv[3])await p.screenshot({path:process.argv[3]})
      await p.locator('.cp456-nets button').nth(1).click()
      assert((await p.locator('section p').first().innerText()).includes('.'))
      await btn('模拟错接').click()
      const bad=await download();assert.equal(bad.status,'BLOCKED');assert.equal(bad.nativeEvidence,null);assert.equal(bad.native,'SIMULATED');assert(bad.diff.length>0);assert.equal(bad.release,false)
      await btn('恢复连接').click()
      assert.match(await p.getByRole('status').innerText(),/^MATCH/)
      console.log(n,k,'OK download, net, fault, restore')
    }
 }
 await p.setViewportSize({width:390,height:844})
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=390));assert.deepEqual(errors,[])
 console.log('12 examples, 24 downloads, 390px width, no page errors')
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
