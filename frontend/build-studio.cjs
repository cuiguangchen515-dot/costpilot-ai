const path=require('node:path'),fs=require('node:fs')
const out=path.resolve(__dirname,'../web')
require('esbuild').buildSync({absWorkingDir:__dirname,entryPoints:['src/studio/entry.tsx'],bundle:true,minify:true,
  outfile:path.join(out,'studio.js'),jsx:'automatic',target:'es2020',legalComments:'inline',
  define:{'process.env.NODE_ENV':'"production"'}})
fs.copyFileSync(path.join(__dirname,'src/studio/index.html'),path.join(out,'index.html'))
fs.writeFileSync(path.join(out,'NOTICE.txt'),['react','react-dom','scheduler'].map(n=>n+'\n'+fs.readFileSync(path.join(__dirname,'node_modules',n,'LICENSE'),'utf8')).join('\n'))
