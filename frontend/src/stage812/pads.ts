import {uniqueJson} from '../stage84/compare88'
type Pin={ref:string,pin:string,raw:string}
type Link={uid:string,channel:string,device:string,footprint:string,symbol:string}
export type Pads={pins:Map<string,Pin>,refs:Map<string,Link|undefined>,error?:string}
function need(ok:unknown,msg:string):asserts ok{if(!ok)throw Error(msg)}
function id(v:unknown){
 need(typeof v==='string'&&v.trim()===v&&v.length&&v.length<=256&&!/[\x00-\x1f]/.test(v),'位号、焊盘号或网络为空或不规范')
 return v
}
function put<T>(m:Map<string,T>,k:string,v:T){
 need(!m.has(k),'重复标识 '+k)
 m.set(k,v)
}
function pin(out:Pads,ref:string,num:unknown,raw:unknown){
 const p=id(num)
 put(out.pins,JSON.stringify([ref,p]),{ref,pin:p,raw:id(raw)})
}
export function readPads(fn:(out:Pads)=>void):Pads{
 const out:Pads={pins:new Map(),refs:new Map()}
 try{
  fn(out)
  need(out.refs.size&&out.refs.size<=3000&&out.pins.size&&out.pins.size<=30000,'需要 1–3000 个器件及 1–30000 个有网焊盘')
  const count=new Set(Array.from(out.pins.values(),p=>p.ref))
  need(count.size===out.refs.size,'存在没有可核对焊盘的器件')
 }catch(e){out.pins.clear();out.refs.clear();out.error=String(e).slice(0,140)}
 return out
}
type Node=(string|Node)[]
export function fromKiCad(footprints:Node[],signal:(p:Node)=>string){
 const rows=(n:Node,k:string)=>n.filter((x):x is Node=>Array.isArray(x)&&x[0]===k)
 return readPads(out=>{
  for(const fp of footprints){
   const names=rows(fp,'property').filter(x=>x[1]==='Reference')
   need(names.length===1,'缺失或重复 Reference')
   const ref=id(names[0][2])
   put(out.refs,ref,undefined)
   for(const pad of rows(fp,'pad')){
    need(['smd','thru_hole'].includes(String(pad[2])),'含机械孔或不支持的焊盘 '+ref)
    signal(pad)
    pin(out,ref,pad[1],rows(pad,'net')[0][1])
   }
  }
 })
}
type RecordHead={type:string,id:string}
type Entry={h:RecordHead,body:string,kind:string,uuid:string}
export function fromNative(entries:Entry[]){
 return readPads(out=>{
  const libs=new Map<string,Map<string,string>>(),devices=new Map<string,Map<string,string>>()
  const comps=new Map<string,Map<string,string>>(),attrs=new Map<string,Map<string,string>>()
  const links:[string,string,string,string][]=[]
  for(const {h,body,kind,uuid} of entries){
   const v=uniqueJson(body),key=id(h.id)
   if(kind==='FOOTPRINT'){
    if(!libs.has(uuid))libs.set(uuid,new Map())
    put(libs.get(uuid)!,id(v.num),key)
   }else if(kind==='DEVICE'){
    const a=v.attributes??{}
    put(devices,uuid,new Map([['Symbol',a.Symbol],['Footprint',a.Footprint]]))
   }else if(h.type==='COMPONENT'){
    put(comps,key,new Map(Object.entries(v.attrs??{})))
   }else if(h.type==='ATTR'){
    if(!['Designator','Footprint','Device'].includes(v.key))continue
    if(!attrs.has(v.parentId))attrs.set(v.parentId,new Map())
    put(attrs.get(v.parentId)!,v.key,v.value)
   }else if(h.type==='PAD_NET'){
    const tuple=JSON.parse(key)
    need(Array.isArray(tuple)&&tuple.length===4&&tuple[0]==='PAD_NET','PAD_NET 格式错误')
    links.push([id(tuple[1]),id(tuple[2]),id(tuple[3]),id(v.padNet)])
   }else throw Error('存在独立 PCB 焊盘')
  }
  const owner=new Map<string,{ref:string,remaining:Map<string,string>}>()
  for(const [key,fields] of comps){
   const a=attrs.get(key),ref=id(a?.get('Designator')),footprint=id(a?.get('Footprint'))
   const device=a?.get('Device')??'',d=devices.get(device)
   const lib=libs.get(footprint)
   need(lib?.size,'缺少封装定义 '+ref)
   put(out.refs,ref,{uid:fields.get('Unique ID')??'',channel:fields.get('Channel ID')??'',device,footprint,
    symbol:d?.get('Footprint')===footprint?d.get('Symbol')??'':''})
   owner.set(key,{ref,remaining:new Map(lib)})
  }
  for(const [key,n,p,net] of links){
   const o=owner.get(key)
   need(o&&o.remaining.get(n)===p,'PAD_NET 与封装图元不匹配 '+key+'.'+n)
   o.remaining.delete(n)
   pin(out,o.ref,n,net)
  }
  for(const {ref,remaining} of owner.values())need(!remaining.size,'缺少 PAD_NET '+ref)
 })
}
export type {Entry}
export function comparePads(a:Pads,b:Pads){
 const changes:{ref:string,pin:string,a:string|null,b:string|null,reason:string}[]=[]
 const codes:string[]=[]
 let exact=0,prefix=0
 if(a.error)codes.push('A '+a.error)
 if(b.error)codes.push('B '+b.error)
 if(!codes.length){
  for(const k of [...new Set([...a.pins.keys(),...b.pins.keys()])].sort()){
   const x=a.pins.get(k),y=b.pins.get(k),p=(x??y)!
   if(x&&y&&x.raw===y.raw){exact++;continue}
   const root=x&&y&&('/'+x.raw===y.raw||'/'+y.raw===x.raw)&&!x.raw.replace(/^\//,'').includes('/')&&!y.raw.replace(/^\//,'').includes('/')
   if(root)prefix++
   changes.push({ref:p.ref,pin:p.pin,a:x?.raw??null,b:y?.raw??null,reason:!x?'ONLY_B':!y?'ONLY_A':root?'PREFIX':'NET'})
  }
 }
 const status:'BLOCKED'|'PAD_DIFF'|'PREFIX_ONLY'|'PAD_MATCH'=codes.length?'BLOCKED':changes.length>prefix?'PAD_DIFF':prefix?'PREFIX_ONLY':'PAD_MATCH'
 return {status,exact,prefix,different:changes.length-prefix,partsA:a.refs.size,partsB:b.refs.size,
  totalA:a.pins.size,totalB:b.pins.size,changes,codes}
}
export async function compareSchematic(file:File,board:Pads){
 need(file.name.toLowerCase().endsWith('.enet')&&file.size>0&&file.size<4000000,'请选择小于 4 MB 的原理图 .enet')
 const bytes=await file.arrayBuffer()
 const sha256=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('')
 const source=uniqueJson(new TextDecoder('utf-8',{fatal:true}).decode(bytes))
 const channels=new Set<string>(),issues:{ref:string,field:string}[]=[]
 const schematic=readPads(out=>{
  for(const [uid,c] of Object.entries<any>(source.components)){
   const p=c.props,ref=id(p.Designator),channel=id(p['Channel ID'])
   need(!('footprintAttrKeys' in c)&&id(p.Symbol)&&uid===id(p['Unique ID']),'需要原理图网表及有效 Unique ID、Symbol')
   need(!channels.has(channel),'原理图通道重复')
   channels.add(channel)
   const link={uid,channel,device:id(p.Device),footprint:id(p.Footprint),symbol:p.Symbol}
   put(out.refs,ref,link)
   const target=board.refs.get(ref)
   for(const k of Object.keys(link) as (keyof Link)[])if(target?.[k]!==link[k])issues.push({ref,field:k})
   for(const [n,v] of Object.entries<any>(c.pinInfoMap)){
    need(String(v.number)===n,'引脚编号冲突')
    pin(out,ref,n,v.net)
   }
  }
 })
 const pads=comparePads(schematic,board)
 return {name:file.name,sha256,status:!issues.length&&pads.status==='PAD_MATCH'?'FIELDS_MATCH':'BLOCKED',
  pads,issues:schematic.error?[]:issues,scope:'SCHEMATIC_ENET_VS_BOARD_B'}
}
