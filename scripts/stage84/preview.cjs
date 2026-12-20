const path=require('node:path'),fs=require('node:fs')
const dir=path.resolve(__dirname,'../../frontend'),es=require('node:module').createRequire(path.join(dir,'package.json'))('esbuild')
const opts={bundle:true,minify:true,write:false,platform:'browser',legalComments:'inline'}
const pages=path.join(dir,'src/stage84')
const js=es.buildSync({...opts,stdin:{contents:"import {Explorer} from './Explorer';import {createRoot} from 'react-dom/client';createRoot(document.getElementById('root')).render(<Explorer/>);",loader:'tsx',resolveDir:pages},jsx:'automatic',define:{'process.env.NODE_ENV':'"production"'},loader:{'.css':'empty'}}).outputFiles[0].text
const css=['explorer.css'].map(f=>fs.readFileSync(path.join(pages,f),'utf8')).join('\n')
fs.writeFileSync(process.argv[2],`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CostPilot S8.12 · 多层布线与网表对照</title><style>body{margin:0;padding:clamp(12px,3vw,42px);background:#f3f6f9}${css}</style><div id="root"></div><script>${js.replaceAll('</script','<\\/script')}</script></html>`)
