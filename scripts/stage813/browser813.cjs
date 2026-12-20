const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert/strict')
const [url,base,dir]=process.argv.slice(2)
async function main(){
 const b=await chromium.launch({executablePath:process.env.CHROME_PATH,args:['--disable-gpu']})
 try{
  const p=await b.newPage({acceptDownloads:true})
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  await p.goto(require('url').pathToFileURL(path.resolve(url)).href)
  await p.getByRole('button',{name:'本地走线对照'}).click()
  const projects=fs.readdirSync(dir).filter(n=>n.endsWith('.zip'))
  assert.equal(projects.length,3)
  for(const file of projects){
   await p.getByRole('button',{name:'清空文件'}).click()
   await p.getByLabel('走线文件 A').setInputFiles(path.join(dir,file))
   await p.getByLabel('走线文件 B').setInputFiles(base)
   await p.locator('[data-decision=COMPARED_FIELDS_MATCH]').waitFor({timeout:6000})
   const [dl]=await Promise.all([p.waitForEvent('download'),p.getByRole('button',{name:'导出走线 JSON'}).click()])
   const data=JSON.parse(fs.readFileSync(await dl.path()))
   assert.equal(data.a.name,file)
   assert.equal(data.pads.exact,12)
   assert.equal(data.status,'ROUTES_MATCH')
   assert.equal(data.a.tracks,24);assert.equal(data.a.vias,6)
   console.log(file,'MATCH 12 pads, 24 tracks, 6 vias')
  }
  assert.deepEqual(errors,[])
 }finally{await b.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
