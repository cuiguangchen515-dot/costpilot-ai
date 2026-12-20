// Supported JLCEDA Pro netlist subset. Never interpret missing records as an empty design.
type Dict=Record<string,unknown>
function obj(value:unknown,label:string):Dict{
  if(!value||typeof value!=='object'||Array.isArray(value))throw Error(label+' 格式不受支持')
  return value as Dict
}
function str(v:unknown,label:string){
  if(typeof v!=='string'||!v.trim()||v.length>256||/[\x00-\x1f]/.test(v))throw Error(label+' 缺失或无效')
  return v.trim()
}

// JSON.parse would silently keep the last of two identical component keys.
// Scan valid JSON tokens, including escaped keys, before using any parsed fields.
function uniqueKeys(text:string){
  const stack:Set<string>[]=[]
  for(const token of text.matchAll(/"(?:[^"\\]|\\.)*"\s*:?|[{}]/g)){
    const t=token[0]
    if(t==='{'){if(stack.length>=64)throw Error('网表嵌套过深');stack.push(new Set())}
    else if(t==='}')stack.pop()
    else if(t.endsWith(':')){
      const key=JSON.parse(t.slice(0,-1)),keys=stack[stack.length-1]
      if(keys.has(key))throw Error('网表存在重复字段，请重新核对原件')
      keys.add(key)
    }
  }
}

export function parseEnet(text:string){
  let raw:unknown
  try{raw=JSON.parse(text)}catch{throw Error('原生网表不是完整的 UTF-8 JSON')}
  uniqueKeys(text)
  const root=obj(raw,'嘉立创网表')
  if(root.version!==undefined&&root.version!=='2.0.0')throw Error('尚未验证此原生网表版本，请保留原文件')
  const components=obj(root.components,'components')
  const parts=new Map<string,string>(),pins=new Map<string,string>()
  for(const value of Object.values(components)){
    const c=obj(value,'器件'),props=obj(c.props,'器件属性')
    const ref=str(props.Designator,'位号')
    if(!/^[A-Z]+\d+$/.test(ref)||parts.has(ref))throw Error('位号无效或重复')
    let val=/^[CR]\d+$/.test(ref)?str(props.Value,ref+' 阻容值'):''
    if(/^R\d+$/.test(ref)&&/^\d+(?:\.\d+)?[kKM]?$/.test(val))val+='Ω'
    parts.set(ref,val)
    const map=obj(c.pinInfoMap,ref+' 引脚表')
    if(!Object.keys(map).length)throw Error(ref+' 没有引脚')
    for(const [id,p] of Object.entries(map)){
      const pin=obj(p,'引脚')
      if('number' in pin&&typeof pin.number!=='string'&&typeof pin.number!=='number')throw Error(ref+' 引脚号类型异常')
      const number=String(pin.number??id)
      if(!/^\d+$/.test(id)||id!==number||pins.has(ref+'.'+id))throw Error(ref+' 引脚编号异常')
      pins.set(ref+'.'+id,str(pin.net,ref+'.'+id+' 网络'))
    }
  }
  if(!parts.size||!pins.size)throw Error('原生网表没有有效器件或引脚')
  return {parts,pins}
}
