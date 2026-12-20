const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert/strict')
const [url,out,root,raw,kit,history]=process.argv.slice(2)
const byExt=(folder,ext)=>path.join(folder,fs.readdirSync(folder).find(n=>n.endsWith(ext)))
async function test(){
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH,args:['--disable-gpu']})
 try{
 const p=await browser.newPage({viewport:{width:1260,height:980},acceptDownloads:true})
 p.setDefaultTimeout(7000)
 const errors=[]
 p.on('pageerror',e=>errors.push(e.message))
 p.on('request',r=>{if(/^https?:/.test(r.url())&&!r.url().startsWith('http://127.0.0.1:'))errors.push(r.url())})
 await p.goto(url.startsWith('http')?url:require('url').pathToFileURL(path.resolve(url)).href)
 const click=name=>p.getByRole('button',{name,exact:true}).click()
 const input=(i,f)=>p.getByLabel('走线文件 '+i).setInputFiles(f)
 const sheet=f=>p.getByLabel('原理图网表 B').setInputFiles(f)
 const wait=async(pads)=>{
  await p.locator('.route-panel > .pad-check[data-state='+pads+']').waitFor()
  await p.locator('.route-summary[data-state=ROUTES_MATCH]').waitFor()
 }
 const pair=async(a,b,status)=>{
  await click('清空文件');await input('A',a);await input('B',b);await wait(status)
 }
 const get=async name=>{
  const [dl]=await Promise.all([p.waitForEvent('download'),click('导出走线 JSON')])
  if(name)await dl.saveAs(path.join(out,name+'.json'))
  const data=JSON.parse(fs.readFileSync(await dl.path()))
  assert.equal(data.version,'S8.12');assert.equal(data.release,false)
  return data
 }
 await click('本地走线对照')
 fs.mkdirSync(out,{recursive:true})
 const fix=n=>path.join(kit,'fixtures',n)
 await pair(fix('A_kicad.zip'),fix('B_native.epro2'),'PREFIX_ONLY')
 await p.locator('.pad-check summary').first().click()
 const prefix=await get('prefix')
 assert.equal(prefix.pads.prefix,49);assert.equal(prefix.decision,'REVIEW')
 console.log('PASS prefix',prefix.pads.prefix)
 await input('A',fix('C_pad_test.epru'))
 await wait('PAD_DIFF')
 const wrong=await get('pad')
 assert.equal(wrong.pads.exact,48);assert.equal(wrong.decision,'BLOCKED')
 assert.deepEqual(wrong.pads.changes,[{ref:'J1',pin:'1',a:'GND',b:'VCC',reason:'NET'}])
 await p.screenshot({path:path.join(out,'wrong.png'),fullPage:true})
 console.log('PASS isolated pad error J1.1, unchanged traces')
 await input('A',fix('D_unpacked.epru'))
 await wait('PAD_MATCH')
 await sheet(fix('E_fields.enet'))
 await p.locator('[data-sheet=FIELDS_MATCH]').waitFor()
 const ok=await get('fields')
 assert.equal(ok.decision,'COMPARED_FIELDS_MATCH');assert.equal(ok.schematic.pads.exact,49)
 await sheet(fix('E_wrong_channel.enet'))
 await p.locator('[data-sheet=BLOCKED]').waitFor()
 const bad=await get('channel')
 assert.equal(bad.decision,'BLOCKED');assert.equal(bad.schematic.pads.exact,49)
 assert.deepEqual(bad.schematic.issues,[{ref:'J1',field:'channel'}])
 console.log('PASS independent field control and J1 channel mutation')
 await p.setViewportSize({width:390,height:844})
 await p.screenshot({path:path.join(out,'narrow.png'),fullPage:true})
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
 await click('移除网表')
 assert.equal((await get()).schematic.status,'NOT_RUN')
 const rawFile=(name,s)=>({name,mimeType:'application/octet-stream',buffer:Buffer.from(s)})
 await sheet(rawFile('bad.enet','{"components":{},"components":{}}'))
 await p.getByRole('alert').waitFor();assert.equal((await get()).decision,'BLOCKED')
 const s=fs.readFileSync(fix('D_unpacked.epru'),'utf8')
 await input('A',rawFile('broken.epru',s.replace(/^\{"type":"PAD_NET".*$/m,'')))
 await wait('BLOCKED')
 assert.equal((await get()).decision,'BLOCKED')
 console.log('PASS missing pad, repeated keys, 390px, reset')
 await p.setViewportSize({width:1260,height:980})
 for(const c of ['BUS4','BUS6','NODE4','NODE6','LDO2','ADC4','ADC6']){
  const base=path.join(root,'baseline',c)
  await pair(byExt(base,'.zip'),byExt(base,'.epro2'),c==='LDO2'?'PAD_MATCH':'PREFIX_ONLY')
  console.log('PASS baseline',c,(await get()).pads.totalB)
 }
 for(const c of ['BUS4','BUS6','NODE4','NODE6']){
  const dir=path.join(raw,c)
  await pair(path.join(dir,'before.epro2'),path.join(dir,'after.epro2'),'PAD_MATCH')
  await sheet(path.join(dir,'schematic.enet'));await p.locator('[data-sheet=FIELDS_MATCH]').waitFor()
  const data=await get();assert.equal(data.decision,'COMPARED_FIELDS_MATCH')
  console.log('PASS before/after and schematic',c,data.pads.exact,data.schematic.pads.exact)
 }
 if(history)for(const c of ['NODE4','NODE6','LDO2']){
  const dir=path.join(history,c)
  await pair(path.join(dir,'before.epro2'),path.join(dir,'after.epro2'),'PAD_MATCH')
  await sheet(path.join(dir,'schematic.enet'));await p.locator('[data-sheet=BLOCKED]').waitFor()
  const v=(await get()).schematic
  assert.equal(v.pads.prefix,c==='LDO2'?0:142);assert.equal(v.issues.length,c==='LDO2'?5:42)
  assert(v.issues.every(i=>i.field==='channel'))
  console.log('PASS historical direct import blocked',c,v.pads.prefix,v.issues.length)
 }
 assert.deepEqual(errors,[]);console.log('PASS no page error / external requests')
 }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1})
