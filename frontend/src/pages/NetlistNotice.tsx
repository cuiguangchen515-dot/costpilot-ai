import type {Reading} from './tel'

export function NetlistNotice({file}:{file?:Reading}){
  if(!file?.data)return null
  if(file.format==='JLCEDA')return <div className="cp-enet">嘉立创原生网表 · 直接核验</div>
  const risks=file.risks??[]
  return <div className="cp-tel">
    <strong>Allegro TEL · {risks.length?'名称需复核':'名称初筛未见异常'}</strong>
    {!!risks.length&&<details>
      <summary>查看 {risks.length} 处名称提示</summary>
      {risks.map((item,i)=><p key={i}>{item.refs.join('、')}　{item.field==='PACKAGE'?'封装名':'器件类型'}<br/>
        <code>{item.name}</code>{!!item.characters.length&&<><br/>需核对的字符　{item.characters.join(' ')}</>}
        {item.overLegacyDefault&&<><br/>超过 16.6 默认的 31 字符，请核对目标工程长度设置。</>}</p>)}
      <p>按保守字符集预检。请保留原库名称，使用嘉立创原生网表可跳过格式转换。</p>
    </details>}
    <div>未验证目标库与 Allegro 导入。</div>
  </div>
}
