const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert/strict')
const [url,out,root,raw,kit]=process.argv.slice(2)
const byExt=(folder,ext)=>path.join(folder,fs.readdirSync(folder).find(n=>n.endsWith(ext)))
async function test(){
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH,args:['--disable-gpu']})
 try{
 const p=await browser.newPage({viewport:{width:1300,height:960},acceptDownloads:true})
 p.setDefaultTimeout(5000)
 const errors=[]
 p.on('pageerror',e=>errors.push(e.message))
 p.on('request',r=>{if(/^https?:/.test(r.url())&&!r.url().startsWith('http://127.0.0.1:'))errors.push(r.url())})
 await p.goto(url.startsWith('http')?url:require('url').pathToFileURL(path.resolve(url)).href)
 const click=name=>p.getByRole('button',{name,exact:true}).click()
 const input=(i,f)=>p.getByLabel('走线文件 '+i).setInputFiles(f)
 const pair=async(a,b,status)=>{
  await click('清空文件')
  await input('A',a);await input('B',b)
  await p.locator('.route-summary[data-state='+status+']').waitFor()
 }
 await click('本地走线对照')
 for(const c of ['BUS4','BUS6','NODE4','NODE6']){
  const clean=byExt(path.join(root,'clean',c),'.zip')
  for(const name of ['before','after'])await pair(clean,path.join(raw,c,name+'.epro2'),'ROUTES_MATCH')
  await pair(byExt(path.join(root,'baseline',c),'.zip'),clean,'SAME_SPANS')
  console.log(c,'PASS before/after, original vs cleaned')
 }
 const ldo=path.join(root,'baseline','LDO2')
 await pair(byExt(ldo,'.zip'),byExt(ldo,'.epro2'),'ROUTES_MATCH')
 console.log('PASS LDO2')
 fs.mkdirSync(out,{recursive:true})
 const fixture=n=>path.join(kit,'fixtures',n)
 await input('B',fixture('B_clean.epro2'))
 for(const [name,f,status] of [['spans','A_original.zip','SAME_SPANS'],['match','C_clean.zip','ROUTES_MATCH'],['width','D_width.kicad_pcb','ROUTE_DIFF']]){
  await input('A',fixture(f))
  await p.locator('.route-summary[data-state='+status+']').waitFor()
  if(name==='width'){
   await p.locator('.route-log button').first().click()
   assert.equal(await p.getByLabel('对照网络').inputValue(),'SDA')
   assert.equal(await p.getByLabel('对照层').inputValue(),'F.Cu')
   await p.screenshot({path:path.join(out,'routes.png'),fullPage:true})
  }
  const [dl]=await Promise.all([p.waitForEvent('download'),click('导出走线 JSON')])
  const file=path.join(out,name+'.json')
  await dl.saveAs(file)
  const data=JSON.parse(fs.readFileSync(file))
  assert.equal(data.status,status);assert.equal(data.release,false)
  console.log('PASS',status,data.left.length,data.right.length)
 }
 await p.setViewportSize({width:390,height:844})
 await p.screenshot({path:path.join(out,'phone.png'),fullPage:true})
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
 const inputText=async(name,s)=>input('A',{name,mimeType:'application/octet-stream',buffer:Buffer.from(s)})
 const d=fs.readFileSync(fixture('D_width.kicad_pcb'),'utf8')
 for(const [name,bad] of [['invalid.zip','bad'],['arc.kicad_pcb',d.replace('(segment','(arc')],['multi.kicad_pcb',d+d],['doubled.kicad_pcb',d.replace('(width 0.21)','(width 0.21)(width 0.20)')]]){
  await inputText(name,bad);await p.getByRole('alert').waitFor()
  assert.equal(await p.locator('.route-summary').count(),0)
  await input('A',fixture('C_clean.zip'))
  await p.locator('.route-summary[data-state=ROUTES_MATCH]').waitFor()
 }
 await inputText('via.kicad_pcb',d.replace('(width 0.21)','(width 0.2)').replace(/\(via\s+\(at ([0-9.]+)/,'(via (at 0.01'))
 await p.locator('.route-summary[data-state=ROUTE_DIFF]').waitFor()
 assert((await p.locator('.route-log').innerText()).includes('通孔'))
 await click('清空文件')
 assert.equal(await p.locator('.route-summary').count(),0)
 assert.deepEqual(errors,[])
 console.log('PASS 390px, via shift, invalid data / recovery x4, reset, no external requests or page errors')
 }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1})
