const path=require('node:path')
const esbuild=require(path.resolve(__dirname,'../frontend/node_modules/esbuild'))
esbuild.buildSync({entryPoints:[path.resolve(__dirname,'quote.ts')],platform:'node',target:'node18',
 bundle:true,format:'cjs',outfile:path.resolve(__dirname,'quote.cjs')})
