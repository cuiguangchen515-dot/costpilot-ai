// Compile the existing price engine once. No web framework or API keys here.
import {compare,defaults,items,cases} from '../frontend/src/stage8/engine'
import {yuan} from '../frontend/src/pages/quote'
import {readFileSync} from 'node:fs'
const {id,count,prices,rules,wire}=JSON.parse(readFileSync(0,'utf8'))
const r=compare(id,{...defaults(),count:String(count),prices,rules,wire})
const rows=r.rows.map(s=>({tier:s.t,width:s.c.board.width,height:s.c.board.height,
  excluded:s.removed,block:s.block,missing:s.quote.missing,items:items(s.c.board.parts),
  knownCNY:yuan(s.quote.known),totalCNY:s.cost===null?null:yuan(s.cost),note:s.note}))
if(cases.length!==18)throw Error('CANDIDATES')
console.log(JSON.stringify({rows,comparison:r.scope}))
