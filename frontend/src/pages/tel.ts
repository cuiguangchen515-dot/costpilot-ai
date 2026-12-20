import {parseEnet} from './enet'
type Risk={field:'PACKAGE'|'DEVICE';name:string;refs:string[];characters:string[];overLegacyDefault:boolean}
type Format='JLCEDA'|'ALLEGRO_TEL'
export type Plan = {profile:string; nets:Record<string,string>; parts:{ref:string;value:string}[]}
type Evidence = {filename:string; bytes:number; sha256:string|null}
type Contents = {pins:Map<string,string>; parts:Map<string,string>}
export type Reading = Evidence & {data?:Contents; error?:string; format?:Format; risks?:Risk[]}
export const limit=256*1024

function parse(text:string,risks:Risk[]):Contents{
  const lines=text.replace(/\r\n/g,'\n').split('\n').map(s=>s.trim()).filter(Boolean)
  const tokens=['$PACKAGES','$A_PROPERTIES','$NETS','$SCHEDULE','$END']
  const sections=lines.filter(s=>s.startsWith('$'))
  if(lines[0]!==tokens[0]||lines[lines.length-1]!==tokens[4]||sections.join('\n')!==tokens.join('\n')||
     lines.indexOf(tokens[2])!==lines.indexOf(tokens[1])+1||lines.indexOf(tokens[4])!==lines.indexOf(tokens[3])+1)
    throw Error('段落缺失、重复或含暂不支持的属性')
  function rows(start:number){
    const body=lines.slice(lines.indexOf(tokens[start])+1,lines.indexOf(tokens[start+1]))
    if(!body.length||body[0]===','||body[body.length-1].endsWith(','))throw Error('空表或续行不完整')
    const rows=body.join('\n').replace(/,\n/g,' ').split('\n')
    if(rows.some(r=>r.length>4096||r.includes(',')))throw Error('行过长或分隔符不受支持')
    return rows
  }
  const parts=new Map<string,string>(),pins=new Map<string,string>(),nets=new Set<string>()
  for(const line of rows(0)){
    const halves=line.split(';'),fields=halves[0].split('!').map(x=>x.trim())
    if(halves.length!==2||fields.length!==3||fields.some(x=>!x))throw Error('器件表格式不受支持')
    const value=fields[2].match(/^(?:'([^']+)'|([^'\s]+))$/)
    if(!value)throw Error('器件值格式不受支持')
    const refs=halves[1].trim().split(/\s+/)
    // Cadence 16.6 syntax permits quoting some non-package fields.
    for(const i of [0,1]){
      const name=fields[i]
      const quoted=i===1&&/^'[^'!]+'$/.test(name)
      const characters=quoted?[]:[...new Set(name.match(/[^A-Za-z0-9_-]/gu)??[])]
      const overLegacyDefault=Array.from(quoted?name.slice(1,-1):name).length>31
      if(characters.length||overLegacyDefault)risks.push({field:i?'DEVICE':'PACKAGE',name,refs,characters,overLegacyDefault})
    }
    for(const ref of refs){
      if(!/^[A-Z]+\d+$/.test(ref)||parts.has(ref))throw Error('位号无效或重复')
      parts.set(ref,value[1]||value[2])
    }
  }
  for(const line of rows(2)){
    const m=line.match(/^\s*(?:'([A-Za-z0-9_]+)'|([A-Za-z0-9_]+))\s*;\s*(.+)$/)
    if(!m)throw Error('网络行格式不受支持')
    const name=m[1]||m[2]
    if(nets.has(name))throw Error('网络名重复')
    nets.add(name)
    for(const id of m[3].trim().split(/\s+/)){
      if(!/^[A-Z]+\d+\.\d+$/.test(id)||pins.has(id))throw Error('引脚无效或重复')
      pins.set(id,name)
    }
  }
  return {parts,pins}
}

export async function readNetlist(file:Pick<File,'name'|'size'|'arrayBuffer'>):Promise<Reading>{
  const base:Evidence={filename:file.name,bytes:file.size,sha256:null}
  if(!file.size||file.size>limit)return {...base,error:'请选择非空且不超过 256 KiB 的文件'}
  let bytes:ArrayBuffer
  try{
    bytes=await file.arrayBuffer()
    if(bytes.byteLength!==file.size)throw Error()
  }catch{return {...base,error:'文件读取不完整，请重新选择'}}
  try{
    const hash=await globalThis.crypto.subtle.digest('SHA-256',bytes)
    base.sha256=Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,'0')).join('')
  }catch{ /* A non-secure context may disable Web Crypto. Keep a review flag. */ }
  let raw:string
  try{raw=new TextDecoder('utf-8',{fatal:true}).decode(bytes)}
  catch{return {...base,error:'无法按 UTF-8 解码'}}
  const format:Format=/^\s*[{[]/.test(raw)||/\.(enet|json)$/i.test(file.name)?'JLCEDA':'ALLEGRO_TEL'
  const risks:Risk[]=[]
  try{
    const data=format==='JLCEDA'?parseEnet(raw):parse(raw,risks)
    return {...base,format,data,risks}
  }
  catch(e){return {...base,format,error:e instanceof Error?e.message:'解析失败'}}
}

// Retain the previous public entry point for archived tests and callers.
export const readTel=readNetlist

function diff(expected:Map<string,string>,actual:Map<string,string>){
  const issues=[]
  let matched=0
  for(const key of new Set([...expected.keys(),...actual.keys()])){
    if(expected.get(key)===actual.get(key))matched++
    else issues.push({key,expected:expected.get(key)??null,actual:actual.get(key)??null})
  }
  return {matched,total:expected.size,issues}
}

export function audit(pages:Plan[],files:(Reading|undefined)[],projectId:string,source:'LOCAL'|'S33_ARCHIVE'){
  const sheets=pages.map(({profile,nets,parts},i)=>{
    const file=files[i]
    const evidence=file?{filename:file.filename,sha256:file.sha256,bytes:file.bytes}:null
    const duplicates=files.flatMap((other,j)=>file?.sha256&&i!==j&&other?.sha256===file.sha256?[j+1]:[])
    const base={page:i+1,profile,evidence,duplicates}
    if(!file?.data)return {...base,status:file?'UNREADABLE':'MISSING',error:file?.error??null,checks:null}
    const input=file.data
    const passive=(ref:string)=>/^[RC]\d+$/.test(ref)
    const pins=diff(new Map(Object.entries(nets)),input.pins)
    const refs=diff(new Map(parts.map(p=>[p.ref,p.ref])),new Map([...input.parts.keys()].map(k=>[k,k])))
    const values=diff(new Map(parts.filter(p=>passive(p.ref)).map(p=>[p.ref,p.value+(p.ref.startsWith('R')?'Ω':'')])),
      new Map([...input.parts].filter(([ref])=>passive(ref))))
    const checks={pins,refs,values}
    return {...base,status:Object.values(checks).some(r=>r.issues.length)?'MISMATCH':'MATCH',error:null,checks}
  })
  const matched=sheets.filter(s=>s.status==='MATCH').length
  const status=!sheets.length||matched!==sheets.length?'BLOCKED':
    sheets.some(s=>s.duplicates.length||!s.evidence?.sha256)?'REVIEW':'MATCH'
  const compatibility=source==='LOCAL'?{compatibility:{
    scope:'FIELD_NAMES_ONLY',targetLibrary:'NOT_VERIFIED',allegroImport:'NOT_TESTED',
    pages:pages.map((_,i)=>{
      const f=files[i]
      return {page:i+1,format:f?.format??null,status:!f?.data?'NOT_CHECKED':
        f.format==='JLCEDA'?'NATIVE':f.risks?.length?'NAME_REVIEW':'NO_NAME_FINDINGS',risks:f?.risks??[]}
    })
  }}:{}
  return {...compatibility,version:'S3.7',source,projectId,scope:'LOCAL_SHEET_PINS_REFS_RC_ONLY',status,matched,sheets,
    unverified:['IC_LED_IDENTITY','FOOTPRINT','FILE_ORIGIN','CROSS_SHEET','NATIVE_ERC_DRC','PHYSICAL']}
}
export type Report=ReturnType<typeof audit>
