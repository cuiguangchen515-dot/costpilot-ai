// Exercise the published Muse instructions in a disposable directory.
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert/strict')
const {pathToFileURL}=require('url'), {spawnSync}=require('child_process'),os=require('os')
async function run(){
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'cp88-'))
 const b=await chromium.launch({executablePath:process.env.CHROME_PATH,args:['--disable-gpu']})
 try{
  fs.cpSync(process.argv[2],dir,{recursive:true})
  const p=await b.newPage({acceptDownloads:true})
  p.setDefaultTimeout(6000)
  await p.goto(pathToFileURL(path.join(dir,'CostPilot_S88.html')).href)
  const folder=path.join(dir,'return88')
  fs.mkdirSync(folder)
  const btn=n=>p.getByRole('button',{name:n,exact:true})
  const check=code=>{
   const t=spawnSync('python',['-B','collect88.py'],{cwd:dir,encoding:'utf8'})
   assert.equal(t.status,code,t.stdout+t.stderr)
   if(code!==1)console.log(t.stdout.split('\n')[0])
  }
  async function download(n,file){
   const [d]=await Promise.all([p.waitForEvent('download'),btn(n).click()])
   await d.saveAs(path.join(folder,file||d.suggestedFilename()))
  }
  await btn('检查七组样例').click()
  await download('导出七组结果')
  await btn('I²C 传感与扩展').click()
  await btn('4 层').click()
  const input=(i,f)=>p.locator('.cp-check input').nth(i).setInputFiles(path.join(dir,'fixtures',f))
  await input(1,'BUS4_wrong.enet')
  await btn('高亮预期网络').click()
  assert.equal(await p.getByLabel('高亮网络').inputValue(),'SDA')
  await download('导出对照 JSON','wrong.json')
  await btn('恢复样例').click()
  await input(0,'BUS4.xml')
  await input(1,'BUS4_ok.enet')
  await p.getByText('BUS4_ok.enet',{exact:true}).waitFor()
  await download('导出对照 JSON','ok.json')
  await download('导出 XML 器件清单')
  await btn('八通道 ADC').click()
  await btn('6 层').click()
  assert.equal(await p.locator('.cp-summary').getAttribute('data-result'),'BLOCKED')
  assert((await p.locator('.cp-warn').innerText()).includes('25'))
  fs.writeFileSync(path.join(folder,'01_review.txt'),'LOCAL TEST ONLY')
  for(const n of ['wrong.json','ok.json','Custom_xml_parts.csv','CostPilot_S88_samples.json']){
   assert.deepEqual(fs.readFileSync(path.join(folder,n)),fs.readFileSync(path.join(process.argv[3],n)))
   console.log(n,'exact replay')
  }
  check(0);check(1)
  fs.unlinkSync(path.join(dir,'Muse_return_S88.zip'))
  fs.unlinkSync(path.join(folder,'wrong.json'))
  check(2)
  console.log('PASS packaged workflow, missing output, overwrite prevented')
 }finally{await b.close();fs.rmSync(dir,{recursive:true,force:true})}
}
run().catch(e=>{console.error(e);process.exitCode=1})
