import {fromKiCad,fromNative,type Pads,type Entry} from '../stage812/pads'
import {uniqueJson} from '../stage84/compare88'
// Local-only, single-board reader. ZIP entries are never written to the file system.
export function requireValue(x:unknown,msg:string):asserts x { if(!x)throw Error(msg) }
const need:typeof requireValue=requireValue
const limit=18*1024*1024
const crcTable=Array.from({length:256},(_,i)=>{
 let v=i
 for(let j=0;j<8;j++)v=(v&1)?0xedb88320^(v>>>1):v>>>1
 return v
})
async function unpack(data:Uint8Array,kind:string){
 const dv=new DataView(data.buffer,data.byteOffset,data.length)
 const u16=(i:number)=>dv.getUint16(i,true),u32=(i:number)=>dv.getUint32(i,true)
 let e=data.length-22
 while(e>=Math.max(0,data.length-65557)&&(u32(e)!==0x06054b50||e+22+u16(e+20)!==data.length))e--
 need(e>=0&&u32(e)===0x06054b50&&u16(e+4)===0&&u16(e+6)===0&&u16(e+8)===u16(e+10),'需要单卷 ZIP')
 let pos=u32(e+16)
 const count=u16(e+10),start=pos,decoder=new TextDecoder('utf-8',{fatal:true})
 need(count<=2000&&start+u32(e+12)===e,'不支持此 ZIP 目录')
 const names=new Set<string>(),entries=[]
 for(let i=0;i<count;i++){
  need(pos+46<=e&&u32(pos)===0x02014b50,'ZIP 目录损坏')
  const end=pos+46+u16(pos+28),name=decoder.decode(data.subarray(pos+46,end))
  need(!names.has(name),'ZIP 存在重名文件')
  names.add(name)
  if(name.toLowerCase().endsWith(kind))entries.push({pos,name})
  pos=end+u16(pos+30)+u16(pos+32)
 }
 need(pos===e&&entries.length===1,'压缩包必须恰有一份 '+kind+' 文件')
 const {pos:p,name}=entries[0],offset=u32(p+42),method=u16(p+10),len=u32(p+20),size=u32(p+24)
 need(!((u16(p+8)&1))&&size>0&&size<=limit&&offset+30<=start&&u32(offset)===0x04034b50,'ZIP 条目超限或加密')
 const nameEnd=offset+30+u16(offset+26),from=nameEnd+u16(offset+28)
 need(from+len<=start&&decoder.decode(data.subarray(offset+30,nameEnd))===name&&u16(offset+8)===method,'ZIP 文件头不一致')
 let out=data.slice(from,from+len)
 if(method===8){
  const stream=new Blob([out]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader()
  out=new Uint8Array(size)
  let used=0
  for(;;){
   const {done,value}=await stream.read()
   if(done)break
   if(value.length+used>size){await stream.cancel();throw Error('解压长度超限')}
   out.set(value,used);used+=value.length
  }
  need(used===size,'ZIP 长度异常')
 }else need(method===0&&size===len,'仅支持未压缩或 Deflate ZIP')
 let crc=-1
 for(const b of out)crc=(crc>>>8)^crcTable[(crc^b)&255]
 need(((~crc)>>>0)===u32(p+16),'板文件 CRC 不匹配')
 return out
}
export type Track={net:string,layer:string,w:number,a:number[],b:number[]}
export type Via={net:string,x:number,y:number,d:number,hole:number}
export type Board={pads:Pads,format:string,layers:string[],tracks:Track[],vias:Via[]}
const number=(x:unknown)=>{
 need((typeof x==='number'||typeof x==='string'&&/^-?\d+(?:\.\d+)?$/.test(x))&&Number.isFinite(Number(x))&&Math.abs(Number(x))<=1e6,'坐标或尺寸无效')
 return Number(x)
}
function units(x:unknown,scale=1){return Math.round(number(x)*scale*10000)}
function netname(s:unknown){
 need(typeof s==='string'&&s.trim()&&s.length<=256,'缺少明确网名')
 return s
}
function validate(board:Board){
 const {layers,tracks,vias}=board
 need([2,4,6].includes(layers.length)&&layers.every((x,i)=>x===(i===0?'F.Cu':i===layers.length-1?'B.Cu':'In'+i+'.Cu')),'仅支持标准 2、4、6 铜层')
 need(tracks.length&&tracks.length<=24000&&vias.length<=10000,'需要 1–24000 段走线，最多 10000 个过孔')
 for(const t of tracks){
  const dx=Math.abs(t.b[0]-t.a[0]),dy=Math.abs(t.b[1]-t.a[1])
  need(layers.includes(t.layer)&&t.w>0&&dx+dy>0,'走线层或尺寸无效')
  need(!dx||!dy||dx===dy,'当前仅支持水平、垂直及 45° 线段')
 }
 for(const v of vias)need(v.d>v.hole&&v.hole>0,'过孔孔径无效')
 return board
}
// Read only top-level routing records; nested footprint graphics are never tracks.
type Node=(string|Node)[]
function kicad(s:string):Board{
 const stack:Node[]=[[]]
 let end=0,count=0
 for(const m of s.matchAll(/"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+/g)){
  const tok=m[0]
  need(!s.slice(end,m.index).trim()&&++count<1800000,'KiCad 文件过大或词法错误')
  end=m.index!+tok.length
  if(tok==='('){need(stack.length<64,'结构嵌套过深');stack.push([])}
  else if(tok===')'){
   need(stack.length>1,'括号不匹配')
   const row=stack.pop()!
   if(stack.length!==2||['version','layers','segment','arc','via','net','footprint'].includes(String(row[0])))stack[stack.length-1].push(row)
  }else stack[stack.length-1].push(tok.startsWith('"')?JSON.parse(tok):tok)
 }
 need(stack.length===1&&stack[0].length===1&&!s.slice(end).trim(),'KiCad 文件不完整')
 const root=stack[0][0]
 need(Array.isArray(root)&&root[0]==='kicad_pcb','需要 KiCad PCB 文件')
 const list=(a:Node,key:string)=>a.filter((v):v is Node=>Array.isArray(v)&&v[0]===key)
 function field(a:Node,key:string,n:number){
  const rows=list(a,key)
  need(rows.length===1&&rows[0].length===n+1&&rows[0].every(v=>typeof v==='string'),'字段缺失或重复 '+key)
  return rows[0].slice(1) as string[]
 }
 const versions=field(root,'version',1)
 need(Number(versions[0])>=20250101&&Number(versions[0])<20270101,'请使用 KiCad 10 命名网表格式')
 need(!list(root,'arc').length,'暂不支持弧形走线')
 need(list(root,'net').every(n=>n.length===2),'暂不支持编号网表')
 const defs=list(root,'layers')
 need(defs.length===1,'层表缺失或重复')
 const layers=defs[0].slice(1).filter(Array.isArray).map(row=>String(row[1])).filter(v=>v.endsWith('.Cu'))
 const seen=new Map<string,string>()
 function signal(r:Node){
  const original=netname(field(r,'net',1)[0]),name=original.replace(/^\//,'')
  need(name&&!name.includes('/')&&(!seen.has(name)||seen.get(name)===original),'层级网名或根路径网名冲突')
  seen.set(name,original)
  return name
 }
 const tracks=list(root,'segment').map(r=>({net:signal(r),layer:field(r,'layer',1)[0],
  w:units(field(r,'width',1)[0]),a:field(r,'start',2).map(x=>units(x)),b:field(r,'end',2).map(x=>units(x))}))
 const vias=list(root,'via').map(r=>{
  need(field(r,'layers',2).join(' ')==='F.Cu B.Cu'&&!r.some(v=>v==='blind'||v==='micro'||v==='buried')&&!list(r,'padstack').length,'仅支持普通通孔')
  const [x,y]=field(r,'at',2).map(v=>units(v))
  return {net:signal(r),x,y,d:units(field(r,'size',1)[0]),hole:units(field(r,'drill',1)[0])}
 })
 return validate({format:'KiCad',layers,tracks,vias,pads:fromKiCad(list(root,'footprint'),signal)})
}
function native(s:string):Board{
 const tracks:Track[]=[],vias:Via[]=[],active=new Map<number,string>(),order=new Map<number,number>()
 const seen=new Set<string>(),layerKeys=new Set<string>()
 let pcb=false,boards=0,kind='',uuid=''
 const entries:Entry[]=[]
 const mil=(v:unknown)=>units(v,.0254)
 for(const line of s.split(/\r?\n/)){
  if(!line.trim())continue
  const split=line.match(/^\{(?:[^"{}]|"(?:[^"\\]|\\.)*")*\}\|\|/)
  need(split,'EPRU 行格式不支持')
  const head=uniqueJson(split[0].slice(0,-2)),k=head.type,raw=line.slice(split[0].length,line.endsWith('|')?-1:undefined)
  if(k==='DOCHEAD'){
   const doc=uniqueJson(raw)
   kind=doc.docType;uuid=doc.uuid
   pcb=kind==='PCB'
   if(pcb)boards++
   continue
  }
  if((pcb&&['COMPONENT','ATTR','PAD_NET','PAD'].includes(k))||(kind==='DEVICE'&&k==='META')||(kind==='FOOTPRINT'&&k==='PAD'))entries.push({h:head,body:raw,kind,uuid})
  if(!pcb)continue
  need(!['ARC','TRACK','CURVE','BEZIER'].includes(k),'暂不支持非直线走线记录')
  if(!['LINE','VIA','LAYER','LAYER_PHYS'].includes(k))continue
  const v=uniqueJson(raw),id=head.id
  need(typeof id==='string'&&!seen.has(k+id),'重复或缺失图元 ID')
  seen.add(k+id)
  if(k==='LAYER'||k==='LAYER_PHYS'){
   const [tag,key]=JSON.parse(id)
   need(!layerKeys.has(k+key),'重复层标识')
   layerKeys.add(k+key)
   need(tag===k&&Number.isInteger(key),'层编号异常')
   if(k==='LAYER_PHYS')order.set(key,number(v.zIndex))
   else if(v.use&&['SIGNAL','TOP','BOTTOM','POWER','PLANE'].includes(v.layerType))active.set(key,v.layerType)
  }else if(k==='LINE'){
   if(!v.netName&&[3,4,5,6,7,8,9,10,11].includes(v.layerId))continue
   tracks.push({layer:String(v.layerId),net:netname(v.netName),w:mil(v.width),
     a:[mil(v.startX),-mil(v.startY)],b:[mil(v.endX),-mil(v.endY)]})
  }else{
   need(v.viaType==='NORMAL'&&v.layerId===12,'仅支持普通通孔')
   vias.push({net:netname(v.netName),x:mil(v.centerX),y:-mil(v.centerY),d:mil(v.viaDiameter),hole:mil(v.holeDiameter)})
  }
 }
 need(boards===1,'需要单 PCB 原生工程')
 const ids=Array.from(active.keys()).sort((a,b)=>order.get(a)!-order.get(b)!)
 need(ids.every(i=>order.has(i))&&new Set(ids.map(i=>order.get(i))).size===ids.length&&active.get(ids[0])==='TOP'&&active.get(ids[ids.length-1])==='BOTTOM','物理层序不完整')
 const layers=ids.map((_,i)=>!i?'F.Cu':i===ids.length-1?'B.Cu':'In'+i+'.Cu')
 for(const t of tracks)t.layer=layers[ids.indexOf(Number(t.layer))]
 return validate({format:'嘉立创',layers,tracks,vias,pads:fromNative(entries)})
}
export async function loadBoard(file:File){
 need(file.size>0&&file.size<=limit,'文件为空或超过 18 MiB')
 const ext=file.name.toLowerCase().split('.').pop()!
 need(['zip','kicad_pcb','epro2','epru'].includes(ext),'文件扩展名不支持')
 const bytes=new Uint8Array(await file.arrayBuffer())
 const copper=ext==='epro2'||ext==='epru'
 const payload=ext==='zip'||ext==='epro2'?await unpack(bytes,copper?'.epru':'.kicad_pcb'):bytes
 const text=new TextDecoder('utf-8',{fatal:true}).decode(payload)
 const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('')
 return {name:file.name,hash,board:copper?native(text):kicad(text)}
}
