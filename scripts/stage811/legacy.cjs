const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),hash=require('crypto'),assert=require('assert/strict')
async function main(){
 const b=await chromium.launch({executablePath:process.env.CHROME_PATH,args:['--disable-gpu']})
 try{
 const p=await b.newPage({viewport:{width:1330,height:950},acceptDownloads:true})
 p.setDefaultTimeout(10000)
 const errors=[],external=[]
 p.on('request',q=>{if(/^https?:/.test(q.url())&&!/^http:\/\/127\.0\.0\.1:/.test(q.url()))external.push(q.url())})
 const panel=p.locator('.cp-check')
 const result=p.locator('.cp-summary')
 const file=(i,v)=>panel.locator('input').nth(i).setInputFiles(v)
 const raw=(n,v)=>({name:n,mimeType:'text/plain',buffer:Buffer.from(v)})
 const readFile=(f)=>fs.readFileSync(f,'utf8')
 async function download(name){
  const [d]=await Promise.all([p.waitForEvent('download'),btn(name).click()])
  return readFile(await d.path())
 }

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
   const blocked=row.name==='ADC6',status=blocked?'BLOCKED':'MATCH'
   const net=path.join(process.argv[prior?7:blocked?8:9],row.name,'schematic.enet')
   const xml=path.join(path.dirname(process.argv[3]),'proof',row.name,'nets.xml')
   assert.equal(await result.getAttribute('data-result'),status)
   await file(1,net)
   await panel.getByText('schematic.enet',{exact:true}).waitFor()
   assert.equal(await result.getAttribute('data-result'),status)
   await file(0,xml)
   await panel.getByText('nets.xml',{exact:true}).waitFor()
   const report=JSON.parse(await download('导出对照 JSON'))
   assert.equal(report.status,status)
   assert.equal(report.matched,row.pins)
   assert.equal(report.release,false)
   assert.equal(report.bindingCheck,'NOT_RUN')
   if(blocked)assert.equal(report.profile,'PCB_LIKE')
   assert.equal((await download('导出 XML 器件清单')).trim().split('\n').length,row.parts+1)
   await btn('恢复样例').click()
   const name=(prior?'CP86_':'CP87_')+row.name+'.epro2'
   assert.equal(await second.count(),1)
   assert.equal(await p.locator('.x-verdict').getAttribute('data-state'),prior?'reported':row.name==='ADC6'?'missing':'partial')
   const [nd]=await Promise.all([p.waitForEvent('download'),second.click()])
   assert.equal(nd.suggestedFilename(),name)
   assert.deepEqual(fs.readFileSync(await nd.path()),fs.readFileSync(path.join(process.argv[prior?5:6],name)))
   console.log(row.name,'layers, GND selection, KiCad SHA and native bytes OK',prior?'reported':row.name==='ADC6'?'missing':'partial')
   const cleaner=p.locator('.c89')
   const marks=cleaner.getByRole('button',{name:/^定位 /})
   const expected={BUS4:1,BUS6:1,NODE4:2,NODE6:1}[row.name]||0
   assert.equal(await marks.count(),expected)
   if(expected){
    const folder=path.join(process.argv[10],row.name)
    const r=JSON.parse(readFile(path.join(folder,'cleanup.json')))
    const select=btn('整理版 · '+r.after+' 段')
    for(let j=0;j<expected;j++){
     await marks.nth(j).click()
     assert.equal(await p.getByLabel('高亮网络').inputValue(),r.changes[j].net)
     assert.equal(await p.locator('.c89-marker line').count(),1)
     await marks.nth(j).click()
    }
    await marks.first().click()
    await select.click()
    assert.equal(await select.getAttribute('aria-pressed'),'true')
    assert.equal(await p.locator('.x-verdict').getAttribute('data-state'),'web-files')
    await btn('走线总览').click()
    assert.equal(await p.locator('.x-view polyline').count(),r.after)
    if(process.argv[4]&&row.name==='NODE4')await p.screenshot({path:process.argv[4]+'-variant.png'})
    for(const title of ['下载 KiCad 工程 ZIP','下载嘉立创工程 EPRO2']){
     const [dl]=await Promise.all([p.waitForEvent('download'),btn(title).click()])
     assert(dl.suggestedFilename().startsWith('CP89_'+row.name+'_'))
     assert.deepEqual(fs.readFileSync(await dl.path()),fs.readFileSync(path.join(folder,dl.suggestedFilename())))
    }
    await btn('原版 · '+r.before+' 段').click()
    assert.equal(await select.getAttribute('aria-pressed'),'false')
    assert.equal(await p.locator('.x-view polyline').evaluateAll(ns=>ns.reduce((t,s)=>t+s.points.length-1,0)),r.before)
    console.log(row.name,'variant pair byte match, markers, reset',r.before,'to',r.after)
   }
   if(g==='ADC'&&n===6&&process.argv[4])await p.screenshot({path:process.argv[4]+'-adc.png'})
  }
 }
 await btn('检查七组样例').click()
 const batch=JSON.parse(await download('导出七组结果'))
 assert.equal(batch.batch.length,7)
 assert.equal(batch.batch.filter(g=>g.status==='MATCH').length,6)
 assert.equal(batch.batch.reduce((t,g)=>t+g.matched,0),540)
 assert.deepEqual(batch.batch.filter(g=>g.status==='BLOCKED').map(g=>g.name),['ADC6'])
 await btn('I²C 传感与扩展').click();await btn('4 层').click()
 const good=readFile(path.join(process.argv[9],'BUS4/schematic.enet'))
 const x=readFile(path.join(path.dirname(process.argv[3]),'proof/BUS4/nets.xml'))
 const cases=[
 ['PIN_NET',(a,v)=>v.pinInfoMap['1'].net='BROKEN'],
 ['PIN_NUMBER',(a,v)=>v.pinInfoMap['1'].number='99'],
 ['PIN_MISSING',(a,v)=>delete v.pinInfoMap['1']],
 ['PIN_EXTRA',(a,v)=>v.pinInfoMap.X={net:'GND',number:'X'}],
 ['SOURCE_ID',(a,v)=>v.props['Unique ID']='wrong'],
 ['BINDING Channel ID',(a,v)=>v.props['Channel ID']='wrong'],
 ['BINDING Symbol',(a,v)=>v.props.Symbol='wrong'],
 ['FOOTPRINT',(a,v)=>v.props['Origin Footprint']='wrong'],
 ['VALUE',(a,v)=>v.props.Value='wrong'],
 ['SOURCE',(a,v)=>delete v.props.Symbol],
 ['PART_MISSING',(a)=>delete a[Object.keys(a)[0]]],
 ['DUPLICATE_CHANNEL',(a,v)=>v.props['Channel ID']=Object.values(a)[1].props['Channel ID']],
 ['Convert to PCB',(a,v)=>v.props['Convert to PCB']='no']]
 for(const [i,[code,change]] of cases.entries()){
   const data=JSON.parse(good),a=data.components
   change(a,Object.values(a)[0])
   await file(1,raw('bad'+i+'.enet',JSON.stringify(data)))
   await panel.getByText('bad'+i+'.enet',{exact:true}).waitFor()
   const r=JSON.parse(await download('导出对照 JSON'))
   assert.equal(r.status,'BLOCKED')
   assert(r.issues.some(q=>q.code===code),code)
   if(!i){
    await btn('高亮预期网络').click()
    assert.equal(await p.getByLabel('高亮网络').inputValue(),r.issues[0].want)
   }
   await btn('恢复样例').click()
   assert.equal(await result.getAttribute('data-result'),'MATCH')
 }
 for(const [idx,v] of [[1,'{"components":{},"components":{}}'],[1,'{'],[1,''],[0,'<!DOCTYPE X>'+x],[0,'<export/>'],[0,x.replace('ref="C1"','ref="C2"')],[0,x.replace('/GND','/sub/GND')]]){
  await file(idx,raw('invalid.'+(idx?'enet':'xml'),v))
  await panel.getByRole('alert').waitFor()
  assert.equal(await result.count(),0)
  assert.equal(await btn('导出对照 JSON').count(),0)
  await btn('恢复样例').click()
 }
 await file(0,raw('csv.xml',x.replace(/<value>[^<]+<\/value>/,'<value>=1+2</value>')))
 await panel.getByText('csv.xml',{exact:true}).waitFor()
 assert((await download('导出 XML 器件清单')).includes("'=1+2"))
 await btn('恢复样例').click()
 await btn('检查七组样例').click()
 if(process.argv[4])await panel.screenshot({path:process.argv[4]+'-check.png'})
 console.log('PASS 7 real pairs, 13 semantic + 7 invalid inputs, reset, highlight, CSV, JSON, seven-case report')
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
 assert.deepEqual(external,[]);assert.deepEqual(errors,[]);console.log('PASS search, empty state, 390px; no page errors')
 }finally{await b.close()}
}
main().catch(e=>{console.error(String(e).slice(0,350));process.exitCode=1})
