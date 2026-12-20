const path=require('node:path'),fs=require('node:fs')
const dir=path.resolve(__dirname,'../../frontend'),es=require('node:module').createRequire(path.join(dir,'package.json'))('esbuild')
const opts={bundle:true,minify:true,write:false,platform:'browser',legalComments:'inline'}
const worker=es.buildSync({...opts,entryPoints:[path.join(dir,'src/pcb/layout.worker.ts')]}).outputFiles[0].text
const pages=path.join(dir,'src/pages')
const src=fs.readFileSync(path.join(pages,'PCBView.tsx'),'utf8').replace(/import Worker4 from [^\n]+/,()=>`class Worker4 extends Worker { constructor(){const url=URL.createObjectURL(new Blob([${JSON.stringify(worker)}],{type:"text/javascript"}));super(url);setTimeout(()=>URL.revokeObjectURL(url),5000)}}`)+"\nimport {createRoot} from 'react-dom/client'; createRoot(document.getElementById('root')).render(<PCBView/>);"
const js=es.buildSync({...opts,stdin:{contents:src,loader:'tsx',resolveDir:pages},jsx:'automatic',define:{'process.env.NODE_ENV':'"production"'},loader:{'.css':'empty'}}).outputFiles[0].text
const css=fs.readFileSync(path.join(pages,'pcb.css'),'utf8')
fs.writeFileSync(process.argv[2],`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CostPilot • PCB 布局与布线</title><style>body{margin:0;padding:clamp(12px,3vw,42px);background:#f3f6f9}${css}</style><div id="root"></div><script>${js.replaceAll('</script','<\\/script')}</script></html>`)
