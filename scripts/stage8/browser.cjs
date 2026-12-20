const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto'),path=require('node:path')
async function run(){
 const url=process.argv[2],art=process.argv[3]
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH,args:['--disable-gpu']})
 try{
 const p=await browser.newPage({viewport:{width:1320,height:1030},acceptDownloads:true})
 p.setDefaultTimeout(6500)
 const errors=[];p.on('pageerror',e=>errors.push(e.message))
 await p.goto(url.startsWith('http')?url:require('node:url').pathToFileURL(path.resolve(url)).href)
 const btn=name=>p.getByRole('button',{name,exact:true}),card=t=>p.locator('[data-tier="'+t+'"]')
 const zip=btn('下载 KiCad 工程 ZIP')
 async function get(button){
  await p.waitForTimeout(250) // Space bursts of file downloads in Chromium.
  const wait=p.waitForEvent('download');await button.click()
  const dl=await wait;return {file:dl.suggestedFilename(),body:fs.readFileSync(await dl.path())}
 }
 const report=async()=>JSON.parse((await get(btn('决策 JSON'))).body)
 await p.locator('.s8-card').first().waitFor()
 const names=['RC','LDO','TIMER','AMP','LED','MCU']
 for(const [i,n] of names.entries()){
   await p.locator('.s8 nav button').nth(i).click()
   await card('direct').click();assert(await zip.isDisabled())
   const no=await report();assert.equal(no.status,'BLOCKED');assert.equal(no.release,false)
   await p.getByLabel('允许取消插接件，改用直焊').check()
   await p.getByLabel('优先目标').selectOption('price')
   assert.equal((await report()).recommendation,null)
   await btn('编辑报价').click();await btn('填入示例价').click();await btn('返回比较').click()
   for(const t of ['direct','standard','guard']){
     await card(t).click()
     const d=await report(),a=d.alternatives.find(x=>x.t===t)
     assert.equal(d.kind,n);assert.equal(d.selected,t);assert.equal(d.status,'REVIEW_ONLY');assert.equal(d.priceSource,'DEMO_OR_MIXED')
     assert.equal(d.recommendation,'direct');assert.equal(a.block.length,0);assert.equal(d.release,false)
     await p.locator('.cp456-nets button').nth(1).click()
     const z=await get(zip);assert.equal(z.file,a.file)
     assert.equal(crypto.createHash('sha256').update(z.body).digest('hex'),a.sha256)
     const csv=await get(btn('物料报价 CSV'))
     assert(csv.file.includes('DEMO'));assert(csv.body.toString().includes('单套位号'))
     if(art&&n==='LDO'&&t==='guard')await p.screenshot({path:art+'-desktop.png'})
   }
   await p.getByLabel('必须保留入口 TVS').check()
   assert.equal((await report()).recommendation,'guard')
   await card('standard').click();assert(await zip.isDisabled())
   await p.getByLabel('整批预算 / 元').fill('0.01');assert.equal((await report()).recommendation,null)
   await p.getByLabel('板数').fill('0');assert(await btn('决策 JSON').isDisabled())
   await p.getByLabel('板数').fill('10')
   console.log(n,'3 ZIP hashes, CSV and JSON, cost, DNP, TVS, budget, invalid quantity OK')
 }
 await p.getByLabel('整批预算 / 元').fill('');await card('guard').click()
 await p.setViewportSize({width:390,height:844})
 if(art)await p.screenshot({path:art+'-mobile.png'})
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=390))
 await btn('编辑报价').click();await btn('清空报价').click()
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=390))
 assert.equal((await report()).status,'QUOTE_INCOMPLETE')
 await p.getByLabel('计入整批板费、装配与线材等附加费').check()
 await p.getByLabel('保护增强附加费').fill('12')
 await p.locator('.s8-offer>input').first().fill('1.12345')
 assert(await zip.isDisabled());await p.locator('.s8-offer>input').first().fill('0.3')
 assert.equal((await report()).priceSource,'USER_INPUT')
 if(url.startsWith('http')){
    await p.setViewportSize({width:1320,height:940})
    await p.locator('a[href="/cost"]').click();await p.getByText('采购报价 · 每件人民币').waitFor()
    assert.equal((await report()).kind,'MCU')
 }
 assert.deepEqual(errors,[]);console.log('PASS 18 packages; no page errors; width 390; release=false')
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
