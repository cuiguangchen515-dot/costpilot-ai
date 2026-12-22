// Exercise the production React component with output from closeout.py.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const React = require('react')
const {renderToStaticMarkup} = require('react-dom/server')
const {buildSync} = require('esbuild')
const report = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'))
const built = buildSync({absWorkingDir:__dirname, entryPoints:['src/studio/Materials.tsx'],
  loader:{'.css':'empty'},write:false,bundle:true,platform:'node',format:'cjs',packages:'external',jsx:'automatic'})
const target = {exports:{}}
new Function('require','module','exports',built.outputFiles[0].text)(require,target,target.exports)
const {lots, Materials} = target.exports
const data = report.materials
const render = count => renderToStaticMarkup(React.createElement(Materials,
  {data,count,file:'RC.epro2',digest:report.flowChecks.editedSha256}))
assert.deepEqual(lots(data.observation,900),[{q:900,cost:516600},{q:1000,cost:457000}])
assert.match(render('3'), /5\.74/)
assert.match(render('900'), /5\.96/)
assert.match(render('1401'), /超过快照库存/)
assert.match(render('0'), /填写下方套数/)
assert.match(render('3'), /C2170129/)
assert.match(render('3'), /2 个待绑定/)
assert.match(render('3'), /当前文件仍需独立 DRC/)
console.log('Materials 8/8')
