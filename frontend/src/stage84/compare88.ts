import fixtures from './fixtures88.json'
type Dict=Record<string,string>
type Row={value:string,footprint:string}
type Binding=Record<string,Dict>
type Example={xml:string,enet:unknown,bindings:Binding,source:string,xmlHash:string,enetHash:string}
export const examples=fixtures as Record<string,Example>
export type Issue={code:string,key:string,want:string,got:string}
const req=(ok:unknown,message:string)=>{if(!ok)throw Error(message)}
const str=(x:unknown)=>typeof x==='string'?x:''
function key(x:unknown){
 const s=str(x)
 req(/^[^\s.\u0000-\u001f]{1,100}$/.test(s),'位号或引脚编号为空，或超出单页格式范围')
 return s
}
function put<T>(map:Map<string,T>,id:string,v:T){
 req(!map.has(id),'重复位号、网络或引脚 '+id)
 map.set(id,v)
}
function parseXml(text:string){
 req(text.length<4_000_000&&!/<!DOCTYPE|<!ENTITY/i.test(text),'XML 超出范围或包含外部声明')
 const dom=new DOMParser().parseFromString(text,'application/xml')
 const root=dom.documentElement
 req(root.tagName==='export'&&!dom.querySelector('parsererror'),'需要 KiCad XML 网表')
 const list=(e:Element,n:string)=>Array.from(e.children).filter(c=>c.tagName===n)
 function one(e:Element,n:string){
  const a=list(e,n);req(a.length===1,'XML 缺少或重复 '+n);return a[0]
 }
 const components=new Map<string,Row>(),pins=new Map<string,string>(),netNames=new Set<string>()
 const parts=one(root,'components'),nets=one(root,'nets')
 req(parts.children.length<=3000&&nets.children.length<=12000,'超过 3000 件或 12000 网')
 for(const c of Array.from(parts.children)){
  req(c.tagName==='comp','未知器件记录')
  const ref=key(c.getAttribute('ref')),value=one(c,'value').textContent??'',footprint=one(c,'footprint').textContent??''
  req(value.trim()&&footprint.trim(),'缺少型号或封装 '+ref)
  put(components,ref,{value,footprint})
 }
 const wired=new Set<string>()
 for(const n of Array.from(nets.children)){
  const raw=n.getAttribute('name')??''
  const net=raw.startsWith('/')?raw.slice(1):raw
  req(n.tagName==='net'&&net.trim()&&!net.includes('/')&&!netNames.has(net),'多层级、空网名或规范化后重名 '+raw)
  netNames.add(net)
  const nodes=list(n,'node');req(nodes.length&&nodes.length===n.children.length,'空网络或未知网络记录 '+raw)
  for(const node of nodes){
   const ref=key(node.getAttribute('ref'))
   req(components.has(ref),'XML 引用未知器件 '+ref)
   put(pins,ref+'.'+key(node.getAttribute('pin')),net)
   wired.add(ref)
  }
 }
 req(pins.size&&pins.size<=30000&&wired.size===components.size,'缺少网络、未列出引脚或超过 30000 脚')
 return {components,pins,netNames}
}
// JSON.parse alone silently replaces repeated properties, including escaped key variants.
export function uniqueJson(text:string){
 req(text.length<4_000_000,'网表超过容量')
 const parsed=JSON.parse(text)
 const stack:Set<string>[]=[]
 for(const t of text.matchAll(/"(?:[^"\\]|\\.)*"\s*:?|[{}]/g)){
  const token=t[0]
  if(token==='{'){req(stack.length<80,'嵌套过深');stack.push(new Set())}
  else if(token==='}')stack.pop()
  else if(token.endsWith(':')){
   const s=JSON.parse(token.slice(0,-1)),top=stack[stack.length-1]
   req(!top.has(s),'JSON 重复字段 '+s);top.add(s)
  }
 }
 return parsed
}
function object(x:unknown){
 req(x&&typeof x==='object'&&!Array.isArray(x),'网表结构不完整')
 return x as Record<string,unknown>
}
export function compare(xml:string,enet:string,bindings?:Binding){
 const a=parseXml(xml),source=object(object(uniqueJson(enet)).components)
 const components=new Map<string,Row>(),pins=new Map<string,string>(),issues:Issue[]=[]
 const add=(code:string,k:string,w:string,v:string)=>issues.push({code,key:k,want:w,got:v||'缺失'})
 const same=(code:string,k:string,w:string,v:unknown)=>{if(w!==v)add(code,k,w,str(v))}
 const channels=new Set<string>()
 let pcb=0,missingSymbols=0,missingChannels=0
 for(const [uid,raw] of Object.entries(source)){
  const c=object(raw),p=object(c.props),r=key(p.Designator)
  const ch=str(p['Channel ID'])
  if('footprintAttrKeys' in c)pcb++
  if(!str(p.Symbol).trim())missingSymbols++
  if(!ch.trim())missingChannels++
  if(!uid.trim()||p['Unique ID']!==uid)add('SOURCE_ID',r,'键与 Unique ID 一致','不一致')
  if(channels.has(ch))add('DUPLICATE_CHANNEL',r,'唯一通道','重复')
  channels.add(ch)
  for(const k of ['Footprint','Device'])if(!str(p[k]).trim())add('BINDING',r,k,'')
  for(const k of ['Add into BOM','Convert to PCB'])same(k,r,'yes',p[k])
  if(bindings&&Object.prototype.hasOwnProperty.call(bindings,r)){
   for(const [k,w] of Object.entries(bindings[r])){
    if(k==='Symbol'&&!p.Symbol)continue
    if(w!==p[k])add('BINDING '+k,r,'样例字段一致','不一致或缺失')
   }
  }
  put(components,r,{value:str(p.Value),footprint:str(p['Origin Footprint'])})
  for(const [id,q] of Object.entries(object(c.pinInfoMap))){
   const v=object(q),addr=r+'.'+key(id)
   if(id!==String(v.number??''))add('PIN_NUMBER',addr,id,String(v.number??''))
   put(pins,addr,str(v.net))
  }
 }
 req(components.size>0&&components.size<=3000&&pins.size<=30000,'器件数或引脚数超出范围')
 const profile=pcb===components.size&&missingSymbols===components.size?'PCB_LIKE':
  pcb||missingSymbols||missingChannels?'INCOMPLETE':'SCH_FIELDS_PRESENT'
 if(profile!=='SCH_FIELDS_PRESENT')issues.unshift({code:'SOURCE',key:'来源',want:'原理图网表',got:profile})
 for(const [ref,row] of a.components){
  const b=components.get(ref)
  if(!b){add('PART_MISSING',ref,row.value,'');continue}
  same('VALUE',ref,row.value,b.value)
  same('FOOTPRINT',ref,row.footprint,b.footprint)
 }
 for(const [r,row] of components)if(!a.components.has(r))add('PART_EXTRA',r,'无',row.value)
 let matched=0
 for(const [k,v] of a.pins){
  if(pins.get(k)===v)matched++
  else add(pins.has(k)?'PIN_NET':'PIN_MISSING',k,v,pins.get(k)??'')
 }
 for(const [k,v] of pins)if(!a.pins.has(k))add('PIN_EXTRA',k,'无',v)
 return {status:issues.length?'BLOCKED':'MATCH',profile,matched,total:a.pins.size,actualPins:pins.size,
  parts:a.components.size,actualParts:components.size,nets:a.netNames.size,missingSymbols,missingChannels,
  bindingCheck:bindings?'SAMPLE_FIELDS':'NOT_RUN',issues,release:false,nativeDRC:'UNKNOWN',
  rows:Array.from(a.components,([ref,v])=>({ref,...v}))}
}
