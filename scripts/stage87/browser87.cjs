const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),hash=require('crypto'),assert=require('assert/strict')
async function main(){
 const b=await chromium.launch({executablePath:process.env.CHROME_PATH,args:['--disable-gpu']})
 try{
 const p=await b.newPage({viewport:{width:1330,height:950},acceptDownloads:true})
 p.setDefaultTimeout(10000)
 const errors=[]
 p.on('pageerror',e=>errors.push(e.message.slice(0,200)))
 const url=process.argv[2]
 await p.goto(url.startsWith('http')?url:require('url').pathToFileURL(path.resolve(url)).href)
 const btn=name=>p.getByRole('button',{name,exact:true})
 await btn('走线总览').waitFor()
 const m=JSON.parse(fs.readFileSync(process.argv[3]))
 for(const [g,title] of Object.entries({NODE:'采集控制板',BUS:'I²C 传感与扩展',ADC:'八通道 ADC',LDO:'稳压器直导试验'})){
  await btn(title).click()
  for(const n of (g==='LDO'?[2]:[4,6])){
   const row=m.find(x=>x.name===g+n)
   await btn(n+' 层').click()
   await p.getByLabel('高亮网络').selectOption('GND')
   for(const l of row.stack){
    await btn(l.layer).click()
    assert.equal(await p.locator('.x-view svg path').count(),l.plane?1:0)
    assert.equal(await p.locator('.x-view polyline').evaluateAll(nodes=>nodes.reduce((n,s)=>n+s.points.length-1,0)),l.tracks)
   }
   await btn('走线总览').click();await p.getByLabel('高亮网络').selectOption('')
   if(g==='NODE'&&n===6&&process.argv[4])await p.screenshot({path:process.argv[4]+'-board.png'})
   const [dl]=await Promise.all([p.waitForEvent('download'),btn('下载 KiCad 工程 ZIP').click()])
   assert.equal(dl.suggestedFilename(),row.file)
   assert.equal(hash.createHash('sha256').update(fs.readFileSync(await dl.path())).digest('hex'),row.sha256)
   const second=btn('下载嘉立创工程 EPRO2')
   const prior=['NODE4','NODE6','LDO2'].includes(row.name)
   const name=(prior?'CP86_':'CP87_')+row.name+'.epro2'
   assert.equal(await second.count(),1)
   assert.equal(await p.locator('.x-verdict').getAttribute('data-state'),prior?'reported':'pending')
   const [nd]=await Promise.all([p.waitForEvent('download'),second.click()])
   assert.equal(nd.suggestedFilename(),name)
   assert.deepEqual(fs.readFileSync(await nd.path()),fs.readFileSync(path.join(process.argv[prior?5:6],name)))
   console.log(row.name,'layers, GND selection, KiCad SHA and native bytes OK',prior?'reported':'pending')
   if(g==='ADC'&&n===6&&process.argv[4])await p.screenshot({path:process.argv[4]+'-adc.png'})
  }
 }
 await p.getByLabel('检索型号').fill('PCA9536D')
 await p.getByRole('checkbox').check()
 assert(await p.locator('tbody').innerText().then(t=>t.includes('PCA9536D')))
 await p.getByLabel('检索型号').fill('XX_MISSING_0123');assert.equal(await p.locator('.x84 tbody tr').count(),0)
 await p.setViewportSize({width:390,height:844})
 if(process.argv[4])await p.screenshot({path:process.argv[4]+'-mobile.png'})
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=390))
 await btn('采集控制板').click()
 await btn('6 层').click()
 await btn('下载嘉立创工程 EPRO2').scrollIntoViewIfNeeded()
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=390))
 assert.deepEqual(errors,[]);console.log('PASS search, empty state, 390px; no page errors')
 }finally{await b.close()}
}
main().catch(e=>{console.error(String(e).slice(0,350));process.exitCode=1})
