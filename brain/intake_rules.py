"""Multi-source requirement review. Evidence never becomes a wiring instruction."""
from collections import defaultdict
import re
import unicodedata

FIELDS={
 'purpose':('主要功能','要解决什么问题？列出必须实现的功能。'),
 'controller':('主控或核心器件','指定型号、允许选型，还是无需主控？'),
 'input':('输入电压','电源输入是多少？请注明 V 或输入范围。'),
 'current':('输入电流','可用电流上限或功耗预算是多少？'),
 'interfaces':('接口与外设','需要哪些传感器、接口或通信方式？'),
 'board':('板框尺寸','可用宽度和高度是多少？例如 50 × 40 mm。'),
 'layers':('板层','有层数限制吗？可填不限。'),
 'placement':('结构与安装','接口方向、安装孔和禁布区有哪些限制？'),
 'pins':('引脚占用','请写明必须保留的引脚与对应外设。'),
 'quantity':('制作数量','需要多少块？请输入正整数。'),
 'budget':('成本目标','每块或整批预算是多少？注明币种和计价范围。'),
 'sourcing':('器件偏好','有国产优先、库存、禁用或指定品牌要求吗？'),
 'materials':('物料裁决','有多个型号的位号，请逐项写明采用哪个型号或处理原则。'),
 'extra':('其他约束','还有哪些温度、精度、采样率或使用环境限制？')}
REQUIRED={'purpose','controller','input','interfaces','board','quantity'}
MULTI={'interfaces','pins','placement','sourcing','extra','purpose'}
MODEL=r'(?<![A-Z0-9])(?:ESP32(?:[-_][A-Z0-9]+)*|STM32[A-Z0-9\-]+|CH32[A-Z0-9\-]+|RP2040|RP2350|ATMEGA[A-Z0-9-]+|GD32[A-Z0-9-]+|STC[0-9][A-Z0-9-]*|N?RF52\d+)(?![A-Z0-9])'
PORT=r'(?<![A-Z0-9])(?:I[²2]C|IIC|UART|USART|SPI|CAN(?:-FD)?|RS[- ]?485|USB(?:[- ]?(?:TYPE[- ]?)?C)?|TYPE[- ]?C|HDMI|PWM|GPIO|ADC|DAC|OLED|LCD|LED|BLE|WIFI|WI-FI|SWD|SDIO|JTAG|ETHERNET|[A-Z]{2,6}\d{2,5}[A-Z]?\b)(?![A-Z0-9])|蓝牙|蜂鸣器|显示屏|按键|继电器|以太网|温湿度传感器|红外传感器|加速度计|(?:光电|增量式|绝对式|磁性)?编码器|电机驱动接口|霍尔传感器'
NUM=r'\d{1,10}(?:\.\d{1,9})?'
VOLT=rf'(?<![.\d])({NUM})\s*(?:V?\s*[-~至–—]\s*({NUM})\s*)?(mV|V|伏)(?![A-Za-z])'
SIZE=rf'({NUM})\s*(mm|cm|毫米|厘米)?\s*[×*xX乘]\s*({NUM})\s*(mm|cm|毫米|厘米)'
# A space before the channel is part of the destination, not its end.
PHASE=r'[ABZUVW]\s*(?:相|通道|[+−-])?'
ENCODER=rf'(?:[A-Za-z0-9一-鿿_-]*编码器|encoder)\s*(?:{PHASE})(?![A-Za-z0-9])'
PIN=r'(?<![A-Za-z0-9])(P[A-K]\d{1,2}|GPIO\d{1,2}|U\d+\.\d+)\s*(?:[:=→]|->|接|连接|用作|分配给)\s*('+ENCODER+r'|[A-Za-z0-9\u4e00-\u9fff._/+-]+)'
ROLES=['需求','BOM','手册','图纸','旧工程','仅存档']


def norm(s):
    return unicodedata.normalize('NFKC',s).strip()


def number(x):
    return f'{float(x):.12f}'.rstrip('0').rstrip('.')


# Keep explicit sensor designations even when no component model exists.
_SENSOR_KIND=r'(?:浊度|温湿度|温度|湿度|压力|水位|流量|电流|光照|气体|液位|距离|加速度|红外|霍尔|水质|PH|CO2)?传感器'
_SENSOR_CODE=r'(?<![A-Z0-9_-])(?=[A-Z0-9_.-]{0,47}\d)[A-Z][A-Z0-9]*(?:[-_.][A-Z0-9]+)*(?![A-Z0-9_-])'
_SENSOR_JOIN=r'\s*(?:的?型号)?\s*(?:为|选用|采用|使用|指定|[:=|])?\s*'
_SENSOR_AFTER=re.compile('('+_SENSOR_KIND+')'+_SENSOR_JOIN+'('+_SENSOR_CODE+')',re.I)
_SENSOR_BEFORE=re.compile('('+_SENSOR_CODE+r')\s*('+_SENSOR_KIND+')',re.I)


def sensor_models(line):
    for phrase in re.split('[。；;，,、\\n]',norm(line)):
        if re.search('不需要|无需|不要|禁止|不使用|取消|不可用|禁用|不接|移除|不采用|不选|不装|删除|去掉',phrase):
            continue
        matches=[m.groups() for m in _SENSOR_AFTER.finditer(phrase)]
        if not matches:
            matches=[(kind,code) for code,kind in _SENSOR_BEFORE.findall(phrase)]
        for kind,code in matches:
            if (len(code)<=48 and not re.fullmatch(MODEL,code,re.I)
                    and not re.fullmatch(r'I2C|RS-?485|UART\d+|SPI\d+|ADC\d+|GPIO\d+|P[A-K]\d+|USB\d+|CAN\d+|[URCJ]\d+',code,re.I)):
                yield kind,code.upper()


def scan(documents,note):
    hits={k:[] for k in FIELDS}
    notices=[]
    parts=[]
    limits=[]
    assignments=defaultdict(dict)
    drawing=[]
    seen=set()
    def alert(s):
        if s not in notices and len(notices)<50:
            notices.append(s)
    def record(key,val):
        val=str(val).strip()[:500]
        mark=(key,val,doc['sha'],loc)
        if not val or mark in seen:return
        if len(hits[key])>=60:
            alert(FIELDS[key][0]+'候选过多，仅列前 60 条，请核对原文。')
            return
        seen.add(mark)
        hits[key].append(dict(value=val,source=doc['name'],at=loc,quote=text[:300],id=doc['sha']))
    for doc in [dict(name='我的说明',role='需求',sha='note',rows=[['行'+str(i),t] for i,t in enumerate(note.splitlines(),1)],annotation='',warnings=[])]+documents:
        role=doc['role']
        if role=='仅存档':continue
        for a in doc['warnings']:
            alert(doc['name']+' · '+a)
        annotated=[['人工标注 '+str(i),t] for i,t in enumerate(doc['annotation'].splitlines(),1)]
        columns={}
        for loc,raw in doc['rows']+annotated:
            text=norm(raw)
            if not text:continue
            manual=loc.startswith('人工标注')
            if role=='BOM' and not manual:
                cells=[v.strip() for v in text.split('|')]
                indices={k:i for i,c in enumerate(cells) for k,p in (
                    ('ref',r'位号|designator|ref(?:erence)?s?'),('model',r'器件型号|型号|物料编码|料号|物料|mpn|part number|元件名称|value|model|名称'),
                    ('qty',r'用量|数量|qty|quantity|个数'),('package',r'封装|package|footprint')) if re.fullmatch(p,c,re.I)}
                if len(indices)>=2:
                    columns=indices
                    continue
                if len(parts)<800:
                    def col(k):
                        return cells[columns[k]][:160] if k in columns and columns[k]<len(cells) else ''
                    parts.append(dict(source=doc['name'],at=loc,ref=col('ref'),model=col('model') or text[:180],
                                      quantity=col('qty'),package=col('package')))
                else:alert('BOM 明细仅汇总前 800 行，请核对原表。')
                continue
            if role=='图纸' and not manual:
                labels=re.findall(MODEL+r'|(?<![A-Z0-9])(?:[RCUJQDLFY]\d{1,4}|IO\d+|GPIO\d+|P[A-K]\d+|SDA|SCL|VDD|VCC|GND|VOUT|VIN|TX|RX|3V3|5V)(?![A-Z0-9])',text,re.I)
                if labels and len(drawing)<180:
                    drawing.append(dict(source=doc['name'],at=loc,quote=text[:240],labels=list(dict.fromkeys(labels))[:20]))
                continue
            if role!='需求' and not manual:
                if role=='手册' and re.search(r'VDD|VCC|VIN|voltage|current|operating|supply|maximum|recommended|引脚|电压|电流|温度|功耗|极限|封装',text,re.I):
                    if len(limits)<80:
                        limits.append(dict(source=doc['name'],at=loc,quote=text[:360]))
                continue
            for s in re.split('[。；;，,\\n]',text):
                s=s.strip().strip('#*')
                if not s:continue
                if re.search(r'\d{13,}',s):
                    alert('发现超长数字，请核对型号和数值。')
                    continue
                if re.search(r'不需要|无需|不要|禁止|不使用|取消|不可用|禁用|不接|移除',s):
                    if re.search('无需主控|不需要主控',s):record('controller','无需主控')
                    if re.search('无需接口|不需要接口',s):record('interfaces','无')
                    record('extra',s)
                    continue
                sensors=list(sensor_models(s))
                for kind,code in sensors:record('interfaces',kind+' '+code)
                goal=re.search(r'(?:项目目标|主要功能|功能需求|用途|功能|目标|需求)\s*[:|]\s*(.+)',s)
                if goal:record('purpose',goal[1])
                elif re.search(r'设计|制作|实现|监测|采集|测量|报警|控制板|记录仪|监控|采样板|控制器|检测板|开发板|驱动板',s):
                    record('purpose',s)
                models=re.findall(MODEL,s,re.I)
                for m in models:record('controller',m.upper())
                if not models:
                    fallback=re.search(r'(?:主控|MCU|核心器件)\s*(?:芯片)?\s*[:|为用选]?\s*([a-zA-Z]+\d[\w-]*|待选型|允许选型|不限)',s,re.I)
                    if fallback:record('controller',fallback[1])
                incoming=re.split(r'输出|VOUT',s,1,flags=re.I)[0]
                if re.search('输入|供电|电源|VIN|V_IN|USB|in(?:put)? voltage',incoming,re.I) and not re.search('极限|绝对最大',s):
                    for m in re.finditer(VOLT,incoming,re.I):
                        if re.search(r'[-−]\s*$',incoming[:m.start()]):
                            alert('存在带符号电压，请手工确认供电和正负极。')
                            continue
                        scale=.001 if m[3].lower()=='mv' else 1
                        vals=[number(float(v)*scale) for v in m.groups()[:2] if v]
                        record('input','–'.join(vals)+' V')
                for m in re.finditer(rf'({NUM})\s*(mA|A|安培|毫安)(?![A-Za-z])',s,re.I):
                    if not re.search('输出|负载',s):
                        qualifiers=re.findall(r'峰值|峰间|瞬时|持续|连续|额定|最大|上限|平均|典型|静态|待机|启动|浪涌|peak|continuous|rms',s[:m.start()],re.I)
                        mode=(qualifiers[-1]+' ') if qualifiers else ''
                        record('current',mode+number(float(m[1])*(.001 if m[2].lower() in ('ma','毫安') else 1))+' A')
                for m in re.finditer(SIZE,s,re.I):
                    if re.search('显示屏|屏幕|安装孔|孔距|封装|元件|模块尺寸',s) and not re.search('板框|板子|板卡|PCB',s,re.I):
                        record('placement',s)
                        continue
                    dim=lambda a,u:number(float(a)*(10 if u in ('cm','厘米') else 1))
                    record('board',('≤ ' if re.search('不超过|最大|以内|≤|上限',s) else '')+
                           dim(m[1],m[2] or m[4])+' × '+dim(m[3],m[4])+' mm')
                for x in re.findall(r'(?<!\d)(双|两|二|四|六|八|[12468])\s*层',s):
                    record('layers',x.translate(str.maketrans('双两二四六八','222468'))+' 层')
                for x in re.findall(r'(?<![.\d])(\d+)\s*(?:套|块|片板|pcs|板子)',s,re.I):
                    record('quantity',str(int(x)))
                qty=re.fullmatch(r'(?:打样数量|生产数量|制作数量|数量)\s*[:|]?\s*(\d{1,7})',s)
                if qty:record('quantity',str(int(qty[1])))
                for m in re.finditer(rf'(?<![.\d])(¥|\$|USD|CNY|RMB|人民币)?\s*({NUM})\s*(人民币|元|美元|USD|CNY|RMB)?',s,re.I):
                    if (m[1] or m[3]) and re.search(r'预算|成本|价格|目标价|单价|不超过|上限|每块|元/|以内',s):
                        unit='USD' if (m[1] or m[3]).upper() in ('$','USD','美元') else 'CNY'
                        record('budget',number(m[2])+' '+unit+(' / 批' if re.search('总预算|总价|整批',s) else ' / 块' if re.search('每块|单价|/块|单板|每套',s) else '（范围待确认）'))
                if re.search('国产|品牌|替代料|立创商城|现货|供应商|进口|物料偏好',s):record('sourcing',s)
                if re.search('安装孔|禁布|板边|靠[上下左右]|[上下左右顶底]侧|[上下左右顶底]边|顶部|底部|[上下左右]方|四角|间距|高度|固定孔|朝向|定位孔',s):record('placement',s)
                for pin,dev in re.findall(PIN,' '+s,re.I):
                    # Keep the human-readable spelling, compare spacing-equivalent phases as one.
                    canonical=re.sub(r'\s+','',dev).upper()
                    dev=assignments[pin.upper()].setdefault(canonical,dev)
                    record('pins',pin.upper()+' → '+dev)
                for x in re.findall(PORT,s,re.I):
                    if x not in models and not re.fullmatch(MODEL,x,re.I) and not any(x.upper() in (kind.upper(),code) for kind,code in sensors):
                        record('interfaces',x.upper().replace('IIC','I2C'))
                if re.search('温度范围|采样率|精度|频率|防水|防尘|工作温度|误差|阻抗|散热|输出电压|隔离|保护',s):record('extra',s)
    conflicts={}
    refs=defaultdict(set)
    for part in parts:
        if part['ref']:
            if (re.fullmatch(r'[A-Za-z]+\d+',part['ref']) and re.fullmatch(r'[1-9]\d{0,7}',part['quantity'])
                    and int(part['quantity'])>1):
                alert(part['source']+' · '+part['at']+' · '+part['ref']+' 只有一个位号，数量为 '+part['quantity']+'。请核对是否为备料或缺少其他位号。')
            for ref in re.split(r'[,，、\s]+',part['ref']):
                if ref:refs[ref.upper()].add(part['model'])
    for ref,models in refs.items():
        if len(models)>1:alert('BOM 位号 '+ref+' 有多个型号，请核实。')
    disputed=[ref for ref,m in refs.items() if len(m)>1]
    if disputed:conflicts['materials']='请明确处理重复位号 '+ '、'.join(disputed[:15])+' 的不同型号。'
    for pin,devs in assignments.items():
        if len(devs)>1:conflicts['pins']='请确认 '+pin+' 分配给哪个器件，或说明复用条件。'
    values={}
    for key,items in hits.items():
        choices=list(dict.fromkeys(x['value'] for x in items))
        if key not in MULTI and len(choices)>1:
            conflicts[key]=FIELDS[key][0]+'来自多处且不一致，请选择或填写最终值。'
        values[key]=('；'.join(choices)[:1800] if key in MULTI else choices[0] if len(choices)==1 else '')
    if any(x['role']=='手册' for x in documents):
        alert('手册为参考资料。请区分推荐工作条件、绝对最大值与板级输入，核对封装和引脚。')
    return dict(drawing=drawing,disputed=disputed,evidence=hits,defaults=values,conflicts=conflicts,notices=notices,parts=parts,limits=limits)
