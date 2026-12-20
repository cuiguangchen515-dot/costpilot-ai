import type {Composition} from './Connections'
import type {Plan,Reading} from './tel'

// Electrical roles are explicit, not inferred from net names or device prefixes.
type Role='supply'|'ground'|'driver'|'passive'|'signal'
const ldo:Record<string,Role>={'U1.1':'ground','U1.2':'driver','U1.3':'supply','U1.4':'driver'}
const timer:Record<string,Role>={'U1.1':'ground','U1.3':'driver','U1.8':'supply'}
const roles:Record<string,Record<string,Role>>={'3V3':ldo,'1V8':ldo,'555':timer}
export type Location={page:number;pin:string;local:string}
type Endpoint=Location & {ref:string;role:Role;expected:string}
type Row={ref:string;net:string;id?:string}
export type Issue={code:string;message:string;net:string;points:Location[]}
export type Scenario='OPEN'|'SHORT'|'CONFLICT'|'WRONG'
export type Input={kind:'PLAN';model:Composition;demo?:Scenario}|{kind:'TEL';page:number;reading:Reading}
function expectedName(page:number,local:string,shared:number[]){
  if(shared.includes(page)){
    if(local==='VIN'||local==='5V')return 'EXT_5V'
    if(local==='GND')return 'COMMON_GND'
  }
  return 'P'+page+'.'+local
}
function report(pages:Plan[],input:Input,projectId:string){
  const issues:Issue[]=[]
  const endpoints=new Map<string,Endpoint>()
  const shared=input.kind==='PLAN'?input.model.sharedPages:[]
  const selected:number[]=[]
  const issue=(code:string,message:string,net:string,points:Endpoint[]=[])=>{
    issues.push({code,message,net,points:points.map(({page,pin,local})=>({page,pin,local}))})
  }
  pages.forEach(({profile,nets},i)=>{
    const page=i+1
    if(input.kind==='TEL'&&input.page!==page)return
    selected.push(page)
    if(!Object.hasOwnProperty.call(roles,profile)){issue('UNKNOWN_TEMPLATE','未声明该页的引脚角色','P'+page);return}
    for(const [pin,local] of Object.entries(nets)){
      const ref='P'+page+'.'+pin
      const role=roles[profile][pin]??(pin.startsWith('U')?'signal':'passive')
      const expected=input.kind==='TEL'?local:expectedName(page,local,shared)
      endpoints.set(ref,{page,pin,local,ref,role,expected})
    }
  })
  let rows:Row[]=[]
  let skipped:string|null=null
  if(!endpoints.size)skipped='没有可核验的图页或引脚'
  if(input.kind==='TEL'){
    const data=input.reading.data
    if(!data)skipped=input.reading.error||'网表无法解析'
    else if(!skipped){
      rows=[...data.pins].map(([pin,net])=>({ref:'P'+input.page+'.'+pin,net}))
      const expected=pages[input.page-1].parts.map(p=>p.ref)
      for(const ref of new Set([...expected,...data.parts.keys()])){
        if(data.parts.has(ref)!==expected.includes(ref))
          issue('PART_SET','器件表与模板位号不一致，需核对 '+ref,'P'+input.page)
      }
    }
  }else{
    const names=new Set<string>()
    for(const g of input.model.nets){
      if(names.has(g.name)||!g.pins.length||!g.name)issue('NET_RECORD','网络为空或重名',g.name)
      names.add(g.name)
      for(const p of g.pins){
        const e=endpoints.get(p.ref)
        if(e&&e.page!==p.page)issue('PAGE_OWNER','引脚页号与位号冲突',g.name,[e])
        rows.push({ref:p.ref,net:g.name,id:p.id})
      }
    }
    // Fault injection changes a private copy only.
    if(input.demo){
      const byRole=(role:Role)=>[...endpoints.values()].filter(e=>e.role===role)
      const power=byRole('supply')[0],ground=byRole('ground')[0]
      const drivers=byRole('driver')
      const other=drivers.find(e=>e.page!==drivers[0]?.page)
      if(input.demo==='CONFLICT'&&!other)skipped='此示例需至少两页'
      else if(power&&ground&&drivers.length){
        if(input.demo==='OPEN')rows=rows.filter(r=>r.ref!==power.ref)
        if(input.demo==='WRONG'){
          const part=byRole('passive').find(e=>e.expected!==ground.expected)
          if(part)for(const r of rows){if(r.ref===part.ref)r.net=ground.expected}
        }
        if(input.demo==='SHORT'||input.demo==='CONFLICT'){
          const [from,to]=input.demo==='SHORT'?[power,ground]:[other!,drivers[0]]
          for(const r of rows)if(r.net===from.expected)r.net=to.expected
        }
      }else skipped='模板角色不完整'
    }
  }
  const seen=new Set<string>(),ids=new Set<string>(),groups=new Map<string,Endpoint[]>()
  if(!skipped){
    for(const {ref,net,id} of rows){
      const e=endpoints.get(ref)
      if(!e){issue('EXTRA_PIN','出现模板以外的引脚 '+ref,net);continue}
      if(!net.trim())continue
      if(seen.has(ref)||id!==undefined&&(!id||ids.has(id)))issue('DUPLICATE_PIN','引脚或 ID 重复',net,[e])
      if(id!==undefined)ids.add(id)
      seen.add(ref)
      const group=groups.get(net)??[]
      group.push(e);groups.set(net,group)
      if(net!==e.expected)issue('NET_MISMATCH',ref+' 应接 '+e.expected+'，当前为 '+net,net,[e])
    }
    for(const e of endpoints.values()){
      if(!seen.has(e.ref))issue('OPEN_PIN',e.ref+' 未连接，应接 '+e.expected,e.expected,[e])
    }
    for(const [net,group] of groups){
      const of=(role:Role)=>group.filter(e=>e.role===role)
      const inputs=of('supply'),grounds=of('ground'),drivers=of('driver')
      if(inputs.length&&grounds.length)issue('POWER_SHORT','供电脚与接地脚处于同一网络',net,[...inputs,...grounds])
      if(drivers.length&&(inputs.length||grounds.length))
        issue('OUTPUT_RAIL','输出与供电或接地脚直连',net,[...drivers,...inputs,...grounds])
      // LDO pins 2 and 4 are the same output. Count output owners, not pad count.
      if(new Set(drivers.map(e=>e.page)).size>1)
        issue('DRIVER_CONFLICT','不同模块的输出被直接并接',net,drivers)
      if(new Set(group.map(e=>e.ref)).size===1)issue('SINGLE_PIN','网络只有一个引脚',net,group)
      if(new Set(group.map(e=>e.page)).size>1&&group.some(e=>!shared.includes(e.page)||!['EXT_5V','COMMON_GND'].includes(e.expected)))
        issue('CROSS_SHEET','存在未经声明的跨页连接',net,group)
    }
  }
  const source=input.kind==='TEL'?(input.reading.format==='JLCEDA'?'LOCAL_ENET':'LOCAL_TEL'):input.demo?'SIMULATED':'PLAN'
  const file=input.kind==='TEL'?{name:input.reading.filename,sha256:input.reading.sha256}:null
  const sheets=selected.map(n=>{
    const list=[...endpoints.values()].filter(e=>e.page===n)
    return {page:n,profile:pages[n-1].profile,expected:list.length,
      observed:skipped?null:list.filter(e=>seen.has(e.ref)).length,
      scope:input.kind==='TEL'?'single':shared.includes(n)?'shared':'isolated',
      drivers:list.filter(e=>e.role==='driver').map(e=>e.pin)}
  })
  const preflight=input.kind==='TEL'&&input.reading.format==='ALLEGRO_TEL'&&input.reading.data?
    {allegro:{scope:'FIELD_NAMES_ONLY',risks:input.reading.risks??[],targetImport:'NOT_TESTED'}}:{}
  return {...preflight,sheets,version:'S3.8',projectId,scope:'TEMPLATE_CONNECTIVITY_ONLY',source,file,selected,shared,
    scenario:input.kind==='PLAN'?input.demo??null:null,
    status:skipped?'NOT_CHECKED':issues.length?'ERRORS':'NO_FINDINGS',reason:skipped,
    expectedPins:endpoints.size,observedPins:skipped?null:seen.size,netCount:skipped?null:groups.size,
    issues,notChecked:['DEVICE_IDENTITY','COMPONENT_VALUES','LOAD_OR_VOLTAGE','GEOMETRY','NATIVE_ERC_DRC','PHYSICAL']}
}
export {report as checkErc}
