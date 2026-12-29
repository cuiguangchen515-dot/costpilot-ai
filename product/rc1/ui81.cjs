// Local guide interaction, using the actual React component without a network or a browser.
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict')
const req=require('node:module').createRequire(path.resolve(__dirname,'../../frontend/package.json'))
const React=req('react'),ts=req('typescript'),render=req('react-dom/server').renderToStaticMarkup
require.extensions['.css']=()=>{}
require.extensions['.tsx']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{
 fileName:f,compilerOptions:{jsx:ts.JsxEmit.ReactJSX,target:ts.ScriptTarget.ES2020,module:ts.ModuleKind.CommonJS}
}).outputText,f)
const {Guide81}=req('./src/studio/Guide81.tsx')
let events=[]
const old=React.useRef
React.useRef=()=>({current:{showModal:()=>events.push('open'),close:()=>events.push('close')}})
let tree
try{tree=Guide81({onMcu:()=>events.push('mcu')})}finally{React.useRef=old}
const html=render(tree)
for(const t of ['V1.0 RC1','PA2 改为 ADC 输入 100 套','PA2 改为状态灯','对照上次核价报告','刷新前先导出'])assert(html.includes(t),t)
function find(el,name){
 if(!el?.props)return
 if(el.type==='button'&&el.props.children===name)return el.props.onClick
 for(const v of React.Children.toArray(el.props.children)){const fn=find(v,name);if(fn)return fn}
}
for(const name of ['使用指南','关闭 ×','使用指南','进入 MCU 最小系统'])find(tree,name)()
assert.deepEqual(events,['open','close','open','close','mcu'])
console.log('GUIDE MATCH | text, open, close and MCU callback | React component only')
