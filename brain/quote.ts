// Compile the existing price engine once. No web framework or API keys here.
import {compare,defaults,items,cases} from '../frontend/src/stage8/engine'
import {yuan} from '../frontend/src/pages/quote'
import {readFileSync} from 'node:fs'
const input = JSON.parse(readFileSync(0,'utf8'))
const runner = require('./quote_runner.cjs')
console.log(JSON.stringify(runner({cases,compare,defaults,items,yuan}, input)))
