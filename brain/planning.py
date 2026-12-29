"""Local architecture proposals, never manufacturing netlists. Costs are integer fen."""
import re
from decimal import Decimal
from intake_files import need
from intake_rules import sensor_models, FIELDS, SIZE, VOLT, norm
from intake import checksum, string

NAMES=['低成本','均衡','高可靠性优先']
FEATURES={'OLED':'OLED','蜂鸣器':'蜂鸣器','LED':'LED','指示灯':'LED','按键':'按键','CAN':'CAN','RS485':'RS485','RS-485':'RS485','温湿度传感器':'温湿度','I2C':'I2C','UART':'UART'}
LINKS={
'ESP32-S3':'https://documentation.espressif.com/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf',
'STM32G474':'https://www.st.com/resource/en/datasheet/stm32g474re.pdf',
'TPT1334':'https://static.3peak.com/res/doc/ds/Datasheet_TPT133x.pdf',
'DRV8874':'https://www.ti.com/product/DRV8874',
'SY8089':'https://www.silergy.com/zh/download/downloadFile?ftype=note&id=3757&type=product',
'AHT20':'https://www.aosong.com/userfiles/files/media/AHT20产品规格书(中文版) B0.pdf',
'SHT4':'https://sensirion.com/media/documents/33FD6951/662A593A/HT_DS_Datasheet_SHT4x.pdf',
'THVD1450':'https://www.ti.com/product/THVD1450',
'TPS62160':'https://www.ti.com/product/TPS62160',
'TPS54360':'https://www.ti.com/product/TPS54360'}
FEN=r'(?:0|[1-9]\d{0,5})(?:\.\d{1,2})?'
SCHEMA='costpilot.circuit-plan/1'


def file_digest(d,history):
    # Browsers serialize integral floats (e.g. 24.0 V) as integers on download.
    def stable(x):
        if isinstance(x,float) and x.is_integer():return int(x)
        if isinstance(x,dict):return {k:stable(v) for k,v in x.items()}
        if isinstance(x,list):return [stable(v) for v in x]
        return x
    return checksum(stable([d,history]))


def check_source(d):
    need(isinstance(d,dict) and d.get('schema')=='costpilot.design-input/1' and
         d.get('state')=='REQUIREMENTS_CONFIRMED' and all(d.get(k) is False for k in
         ['release','readyForAutomaticRouting','approvedForFabrication']) and
         string(d.get('name'),100) and d['name'].strip() and
         re.fullmatch('[0-9a-f]{64}',d.get('sourceDigest','')),'请先在项目资料中确认需求，或导入 .design.json')
    r=d['requirements']
    n=d['normalized']
    need(isinstance(r,dict) and set(r)==set(FIELDS) and all(string(x,2500) for x in r.values())
         and all(r[k].strip() for k in ('purpose','interfaces','board','controller','quantity','input')),
         '缺少已确认的设计字段')
    need(type(n['quantity']) is int and 0<n['quantity']<10000000 and str(n['quantity'])==r['quantity'],'数量与原需求不一致')
    m=re.fullmatch(VOLT,r['input'],re.I)
    need(m and 0<float(m[1])<=float(m[2] or m[1])<100000,'仅支持明确正直流输入，暂不支持无源或多电源输入')
    vin=[float(x)*(.001 if m[3].lower()=='mv' else 1) for x in (m[1],m[2] or m[1])]
    need(n['input_V']==vin and all(type(v) in (float,int) for v in n['input_V']),'电压数据与原需求不一致')
    m=re.fullmatch(r'(?:≤\s*)?'+SIZE,r['board'],re.I)
    if m:
        def mm(x,u):return float(x)*(10 if u.lower() in ('cm','厘米') else 1)
        board=dict(width=mm(m[1],m[2] or m[4]),height=mm(m[3],m[4]),upperBound=r['board'].startswith('≤'))
        need(board==n['board_mm'] and min(board['width'],board['height'])>0,'板框与原需求不一致')
    else:need(n['board_mm'] is None and r['board'] in ('不限','允许选型'),'缺少板框信息')
    need(type(d['bom'])==list and len(d['bom'])<=800 and all(type(row)==dict and
         all(string(row.get(k),200) for k in ('model','quantity','ref','package')) for row in d['bom']),'物料明细异常')
    need(type(d['cautions'])==list and len(d['cautions'])<=100 and
         all(string(v,1500) for v in d['cautions']),'复核提示异常')
    return r


def change(state,command):
    c=norm(command).strip('。').strip()
    need(c and len(c)<=500,'请输入修改要求')
    need(re.search(r'[A-Za-z0-9一-龥]',c),'请输入修改要求')
    for part in re.split(r'[,;，；。\n]+',c):
        x=re.sub(r'\s+','',part)
        if not x:continue
        if re.fullmatch(r'(?:把|将)?(?:生产|制作|打样)?(?:数量|批量)(?:改为|改成|调整为|设置为|换成)?[1-9]\d{0,6}',x):
            x+='套'
        if x in ('去掉显示屏','取消显示屏','删除显示屏','移除显示屏'):x='去掉OLED'
        if x in ('增加显示屏','加上显示屏','添加显示屏'):x='增加OLED'
        m=re.fullmatch(r'(?:把|将)?(?:生产|制作|打样)?(?:数量|批量)?(?:改为|改成|调整为|设置为|换成)?([1-9]\d{0,6})(?:块|套|片|PCS)',x,re.I)
        if m:state['qty']=int(m[1]);continue
        m=re.fullmatch(r'(?:把|将)?(单板|每块|整批|总)?预算(?:改为|改成|调整为|设为|不超过)?('+FEN+r')(?:元|CNY)(/块|/批)?',x,re.I)
        if m:
            scope=m[1] or m[3]
            need(scope,'预算请写明单板或整批')
            total=scope in ('整批','总','/批')
            need(not m[3] or total==(m[3]=='/批'),'预算范围矛盾')
            state['budget']=[int(Decimal(m[2])*100),total];continue
        m=re.fullmatch(r'(?:把|将)?(?:输入电压|供电|输入)(?:改为|改成|调整为|设为)?(\d{1,3}(?:\.\d{1,3})?)V',x,re.I)
        if m:
            need(float(m[1])>0,'请输入正电压')
            state['vin']=[float(m[1])]*2;continue
        m=re.fullmatch(r'(?:把|将)?(SDA|SCL|CAN_RX|CAN_TX|ENC_A|ENC_B)(?:改到|改为|接到|接|换成|改成)(GPIO\d{1,2}|P[A-K]\d{1,2})',x,re.I)
        if m:state['pinEdits'][m[1].upper()]=m[2].upper();continue
        m=re.fullmatch(r'(增加|添加|加入|加上|保留|去掉|删除|取消|移除)(?:一个|一组|一路)?(.+?)(?:接口|模块|显示屏)?',x,re.I)
        if m and m[2].upper() in FEATURES:
            state['features'][FEATURES[m[2].upper()]]=m[1] not in ('去掉','删除','取消','移除')
            continue
        if x in ('国产优先','优先国产','仅限国产','不限产地','取消国产优先'):
            state['origin']='仅限国产' if x=='仅限国产' else '不限' if x in ('不限产地','取消国产优先') else '国产优先'
            continue
        m=re.fullmatch(r'(?:选择|切换到|改成|切换为|改为)?(低成本|均衡|高可靠性|高可靠)(?:优先)?(?:方案)?',x)
        if m:state['tier']={'低成本':0,'均衡':1}.get(m[1],2);continue
        need(False,'未执行任何修改。未识别「'+part[:60]+'」，请参考输入框下方示例。')


def project_state(r,d,history):
    cash=norm(r['budget'])
    m=re.search(r'(?<![\d.])('+FEN+r')\s*(?:CNY|元|RMB)',cash,re.I)
    limit=None
    if m and not re.search('美元|USD',cash,re.I):
        limit=[int(Decimal(m[1])*100),bool(re.search('总|批',cash))]
    sourcing=r['sourcing']
    state=dict(qty=d['normalized']['quantity'],vin=d['normalized']['input_V'],budget=limit,origin=
        '仅限国产' if re.search('仅.*国产|只用国产|全国产',sourcing) else '国产优先' if '国产' in sourcing else '不限',
        tier=1,features={},pinEdits={},prices={})
    need(type(history)==list and len(history)<=120,'修改记录异常或已满 120 条')
    for item in history:
        if string(item,500):change(state,item)
        else:
            need(type(item)==dict and set(item)=={'sku','fen'} and string(item['sku'],260)
                 and type(item['fen'])==int and 0<=item['fen']<=99999999,'请检查物料单价')
            state['prices'][item['sku']]=item['fen']
    return state


def capabilities(r,state):
    s=(r['interfaces']+'；'+r['purpose']).upper().replace('I²C','I2C')
    flags=set()
    for word,feat in FEATURES.items():
        match=re.search(r'(?<![A-Z0-9])'+re.escape(word)+r'(?![A-Z0-9])',s) if word.isascii() else word in s
        if match:flags.add(feat)
    for word in ('编码器','CAN-FD','电机','温湿度','SPI','USB','TYPE-C','蓝牙','WIFI'):
        if word in s:flags.add(word)
    if '电机驱动' in r['placement'] or any('DRV8874' in x['model'].upper() for x in r.get('bom',[])):flags.add('电机')
    if 'IIC' in s:flags.add('I2C')
    if '显示屏' in s and 'OLED' not in s:flags.add('显示屏')
    if '显示屏' in flags and state['features'].get('OLED') is not None:flags.discard('显示屏')
    if '编码器' in r['pins']:flags.add('编码器')
    if 'CAN-FD' in flags:flags.add('CAN')
    for f,on in state['features'].items():
        if on:flags.add(f)
        else:flags.discard(f)
    return flags


def specified_sensors(d,r):
    """Legacy plans may contain the part in an evidence excerpt only."""
    found={}
    def collect(text,src,at):
        if not isinstance(text,str):return
        for kind,code in sensor_models(text):
            need(len(found)<60 or code in found,'指定传感器过多，请拆分方案')
            if code not in found or found[code]['source']=='已确认接口' and at:
                found[code]=dict(kind=kind,source=src,at=at)
    collect(r['interfaces'],'已确认接口','')
    if 'interfaces' not in d.get('manualFields',[]):
        collect(r['purpose'],'已确认用途','')
        roles={x['sha256']:x['role'] for x in d.get('sources',[])}
        seen=set()
        for rows in d.get('evidence',{}).values():
            for item in rows:
                if item.get('id')!='note' and roles.get(item.get('id'))!='需求':continue
                text=item.get('quote','')
                if text not in seen:
                    seen.add(text)
                    collect(text,item.get('source','需求原文'),item.get('at',''))
        collect(d.get('originalBrief',''),'我的说明','')
    return found


def proposal(d,r,st,tier):
    parts=[];links=[];alerts=[];groups={}
    def issue(text,block=False):
        row={'level':'BLOCK' if block else 'REVIEW','text':text}
        if row not in alerts:alerts.append(row)
    def group(name,desc):
        groups[name]=desc
    def add(name,model,fen,amt=1,brand='待核',note='',ref='',sku=None):
        sku=sku or model
        manual=sku in st['prices']
        cost=st['prices'].get(sku,fen)
        url=next((u for head,u in LINKS.items() if model.upper().startswith(head)),None)
        parts.append(dict(group=name,model=model,sku=sku,ref=ref,units=amt,unitFen=cost,
            basis='用户录入' if manual else '假设' if fen is not None else '待询价',
            brand=brand,note=note,url=url,subtotal=amt*cost if cost is not None else None))
    def link(a,signal,b):links.append(dict(a=a,net=signal,b=b))
    specified=specified_sensors(d,r)
    F=capabilities({**r,'bom':d['bom']},st)
    vin=st['vin'];lo,hi=vin
    domestic=st['origin']!='不限'
    cpu=r['controller'].upper()
    auto=cpu in ['不限','允许选型','待选型']
    if auto:cpu='STM32G474' if F&{'电机','编码器','CAN-FD'} else 'ESP32-S3'
    esp=bool(re.fullmatch(r'ESP32-S3(?:-WROOM-1(?:U)?(?:-[A-Z0-9]+)?)?',cpu))
    stm=bool(re.fullmatch(r'STM32G474(?:R[BCE]T[67]?)?',cpu))
    if not (esp or stm):issue('主控 '+cpu+' 暂无已建模的引脚资源，保留原型号并停止自动分配。',True)
    core='主控'
    model={'ESP32-S3':'ESP32-S3-WROOM-1','STM32G474':'STM32G474RET6'}.get(cpu,cpu)
    group(core,('允许选型，建议 ' if auto else '保留指定系列 · ')+model)
    add(core,model,1250 if esp else 2450 if stm else None,brand='乐鑫 · 大陆' if esp else 'ST · 海外' if stm else '待核',
        note='系列细分建议，需复核后缀、封装和存储容量' if model!=cpu else '核对封装和引脚表')
    add(core,'最小系统外围包',120 if esp else 240,note='去耦、复位、启动配置和编程接口待细化',sku='核心外围/'+model)
    if esp:issue('模组天线净空、启动配置、下载接口及峰值供电需要复核。')
    if stm:issue('核对 LQFP64 封装、时钟、调试口及模拟电源。')
    if F&{'蓝牙','WIFI'} and not esp:issue('当前主控未规划无线模块。',True)
    if st['features'].get('温湿度') is False and '温湿度' in r['purpose']:
        issue('温湿度采集仍为原始目标，删除传感器后需明确替代采集方式。',True)
    if st['features'].get('OLED') is False and '显示' in r['purpose']:
        issue('原始功能包含显示，请确认替代提示方式或签署需求变更。',True)
    if 'CAN-FD' in F and not stm:issue('未建模当前主控的 CAN FD 控制器。',True)
    if 'CAN-FD' in F and 'CAN' not in F:issue('CAN FD 需求仍存在，不能直接删除 CAN 接口。',True)
    if '显示屏' in F:issue('显示屏规格未知，请确认型号、接口及电压。',True)
    if 'USB' in F or 'TYPE-C' in F:
        group('USB-C','按 5 V 受电口估算，未含数据或 PD 协商')
        add('USB-C','Type-C 受电口及 CC 配置',95)
        link('USB-C','VBUS · 待确认','输入电源')
        if lo!=5 or hi!=5:issue('输入与默认 5 V USB 受电假设冲突，需确认独立电源或协议方案。',True)
        if not re.search('USB-?C|TYPE-?C',r['interfaces'],re.I) or re.search('数据|下载|USB通信|PD',r['interfaces']+r['purpose'],re.I):
            issue('未确认 USB 数据角色、端口类型或协商方式。',True)
    power='输入电源'
    rated=None
    if lo==hi==3.3:
        group(power,'外部提供稳定 3.3 V，需确认误差和纹波')
        add(power,'3.3 V 电源接口及滤波',75)
    elif 4<=lo and hi<=5.5 and tier==0:
        group(power,'同步降压至 3.3 V')
        add(power,'SY8089',95,brand='矽力 · 待核',note='2.7–5.5 V 输入，核实容差和降额')
        rated=2
    elif 4<=lo and hi<=17 and tier<2:
        group(power,'宽输入同步降压至 3.3 V')
        add(power,'TPS62160',450,brand='TI · 海外',note='3–17 V 输入，1 A 级')
        rated=1
    elif 4.5<=lo and hi<=60:
        group(power,'宽输入降压至 3.3 V')
        add(power,'TPS54360',860,brand='TI · 海外',note='4.5–60 V 输入，3.5 A 级，复核占空比')
        rated=3.5
    else:
        group(power,'未匹配调压器')
        add(power,'调压方案待选',None)
        issue('电压范围未覆盖，需单独设计电源，禁止直接连接主控。',True)
    if rated:
        add(power,'降压外围包',185 if hi<=17 else 350,sku='电源外围/'+parts[-1]['model'],note='含电感、补偿、反馈及输入输出电容估算')
        issue('稳压器额定值仅作初筛，需复核温升、输入瞬态、输出纹波和器件降额。')
    link(power,'3V3 / GND · 目标',core)
    add(power,'输入去耦与保护预留',80 if hi<=5.5 else 280,sku='基础保护/'+format(float(hi),'.14g'))
    if tier>0:
        add(power,'反接及过流保护预留',160 if hi<=5.5 else 390,sku='反接/'+format(float(hi),'.14g'))
    if tier==2:
        group('监测','电源监测与接口保护余量')
        add('监测','复位监控与测试点',195)
        add('监测','接口瞬态防护预留',110*max(1,len(F&{'USB','CAN','RS485','编码器','电机'})),sku='防护/'+','.join(sorted(F)))
        link('监测','复位请求 · 待核',core)
    if '电机' in F and tier==0:issue('低成本档未计专用过流及反接保护，需要独立安全设计。',True)

    # Signals describe functional relationships, not copper connectivity.
    pool=({'SDA':'GPIO4','SCL':'GPIO5','CAN_RX':'GPIO6','CAN_TX':'GPIO7',
           'TX':'GPIO17','RX':'GPIO18','LED':'GPIO8','KEY':'GPIO9','BEEP':'GPIO10',
           'SCK':'GPIO12','MOSI':'GPIO11','MISO':'GPIO13','CS':'GPIO14',
           'ENC_A':'GPIO15','ENC_B':'GPIO16','RS_TX':'GPIO1','RS_RX':'GPIO2','RS_DIR':'GPIO21'}
          if esp else {'SDA':'PB9','SCL':'PB8','CAN_RX':'PA11','CAN_TX':'PA12',
           'ENC_A':'PA0','ENC_B':'PA1','TX':'PA2','RX':'PA3','LED':'PB0','KEY':'PB1','BEEP':'PB2',
           'SCK':'PA5','MOSI':'PA7','MISO':'PA6','CS':'PA4','RS_TX':'PA2','RS_RX':'PA3','RS_DIR':'PB5'}
          if stm else {})
    pins={};busy={};explicit=set()
    def assign(sig,pin,source):
        if pin in busy and busy[pin]!=sig:issue(pin+' 同时分给 '+busy[pin]+' 和 '+sig+'。',True)
        if sig in pins and pins[sig]['pin']!=pin:issue(sig+' 指向多个引脚，请回到需求核对。',True)
        if pin not in pool.values() or (stm and sig in pool and pool[sig]!=pin):
            issue(pin+' / '+sig+' 超出本版已建模的引脚组合，需核对复用功能。',True)
        pins[sig]=dict(signal=sig,pin=pin,source=source)
        busy[pin]=sig
    for row in re.split('[；;，,。\n]',r['pins']):
        if not row.strip():continue
        m=re.fullmatch(r'\s*(GPIO\d{1,2}|P[A-K]\d{1,2})\s*(?:→|->|:|：|连接|接|=)\s*(.+)',row,re.I)
        if not m:issue('引脚要求需手工确认 · '+row[:70],True);continue
        label=re.sub(r'\s+','',m[2]).upper()
        sig={'编码器A相':'ENC_A','编码器B相':'ENC_B','编码器A':'ENC_A','编码器B':'ENC_B',
             'CANTX':'CAN_TX','CANRX':'CAN_RX','按键':'KEY','蜂鸣器':'BEEP'}.get(label,label)
        explicit.add(sig)
        if sig not in st['pinEdits']:assign(sig,m[1].upper(),'原需求')
    for sig,pin in st['pinEdits'].items():
        assign(sig,pin,'方案改动')
    used=set()
    def bind(sig,to):
        used.add(sig)
        if sig not in pins and sig in pool:
            assign(sig,pool[sig],'候选')
        if sig not in pins:issue(sig+' 暂无引脚分配',True)
        link(core+' · '+pins.get(sig,{}).get('pin','待分配'),sig,to)
    load=500 if esp else 150 if stm else 0
    i2c=F&{'温湿度','OLED','I2C'}
    if i2c:
        if st['features'].get('I2C') is False:issue('外设需要 I2C，请恢复总线或更换接口。',True)
        group('I2C','共享 3.3 V 总线 · 上拉需核对总电容及模块自带电阻')
        bind('SDA','I2C');bind('SCL','I2C')
        add('I2C','RS-03K4701FT',3,2,'风华 · 大陆','4.7 kΩ 初值，需验算上升时间')
        if not (F&{'温湿度','OLED'}):
            add('I2C','I2C 信号排针',45)
            link('I2C','SDA / SCL','外部端口')
    fixed=[code for code,h in specified.items() if h['kind']=='温湿度传感器' or code in ('AHT20','SHT40','SHT45')]
    if fixed and '温湿度' not in F:issue('需求指定了温湿度器件，请核实移除或保留。',True)
    if '温湿度' in F and (not fixed or len(fixed)==1 and fixed[0] in ('AHT20','SHT40','SHT45')):
        group('温湿度','数字温湿度采集')
        if (fixed and fixed[0]=='AHT20') or (not fixed and (domestic or tier==0)):
            add('温湿度','AHT20',375,brand='奥松 · 大陆',note='I2C，地址 0x38')
        else:
            sht=fixed[0] if fixed else ('SHT40' if tier==1 else 'SHT45')
            add('温湿度',sht,740 if sht=='SHT40' else 1600,brand='Sensirion · 海外')
        link('I2C','SDA / SCL','温湿度');load+=10
    if 'OLED' in F:
        group('显示','默认 3.3 V I2C 模组，核实地址和电平')
        add('显示','SSD1306 OLED 模组',690,brand='模组待核',note='未指定规格，暂按 I2C 版本')
        link('I2C','SDA / SCL','显示');load+=60
        issue('显示模组的 I2C 地址、上拉电压和供电规格需复核。')
    if 'CAN' in F:
        group('CAN','3.3 V 收发器 · 终端按总线拓扑配置')
        add('CAN','TPT1334',345,brand='思瑞浦 · 大陆')
        add('CAN','总线接口与可选终端',120)
        bind('CAN_RX','CAN');bind('CAN_TX','CAN')
        link('CAN','CANH / CANL','总线端口')
        load+=80
        if esp:issue('按经典 CAN 控制器估算，核实速率及终端。')
    if 'RS485' in F:
        group('RS485','半双工，复核偏置和终端')
        add('RS485','THVD1450',490,brand='TI · 海外')
        for sig in ('RS_RX','RS_TX','RS_DIR'):bind(sig,'RS485')
        link('RS485','A / B','外部总线');load+=80
    for flag,signals in [('UART',['TX','RX']),('SPI',['SCK','MOSI','MISO','CS'])]:
        if flag in F:
            group(flag,'3.3 V 逻辑接口，外部负载未计')
            add(flag,flag+' 信号排针',45)
            for sig in signals:bind(sig,flag)
    for flag,sig,part,cost,ma in [('LED','LED','KT-0603R',8,10),('蜂鸣器','BEEP','有源蜂鸣器及驱动',110,40),('按键','KEY','轻触开关与上拉',26,2)]:
        if flag in F:
            group(flag,'3.3 V 外设，需校核驱动及极性')
            add(flag,part,cost,brand='匡通 · 大陆' if flag=='LED' else '待核')
            if flag=='LED':add(flag,'RS-03K1001FT',3,brand='风华 · 大陆',note='限流初值，需计算亮度')
            bind(sig,flag);load+=ma
    if '编码器' in F:
        group('编码器','一路 A/B 输入，需确认差分、单端或开集电极')
        add('编码器','编码器连接及调理预留',250)
        bind('ENC_A','编码器');bind('ENC_B','编码器');load+=40
        issue('编码器输出电平和接口类型未确认，不能认定与 MCU 直连兼容。',True)
    if '电机' in F:
        group('电机','独立动力域，驱动类型、轴数及保护待确认')
        link('动力电源待核','VM · 独立核查','电机')
        link(core,'控制与故障反馈 · 待分配','电机')
        issue('确认板级输入与动力母线是否相同，补齐电机类型、各轴连续及堵转电流、驱动控制和散热。',True)
        if not any('DRV8874' in x['model'].upper() for x in d['bom']):
            add('电机','驱动级待选',None)
        elif lo<4.5 or hi>37:issue('若直接使用输入作 VM，超出 DRV8874 的 4.5–37 V 工作范围。',True)
        if re.search(r'六轴|6\s*轴',r['purpose']):issue('六轴需求与当前驱动通道、单路编码器的对应关系未确认。',True)
    for sig in sorted((explicit|set(st['pinEdits']))-used):
        issue('保留但未映射的信号 '+sig+'，请核实接口用途。',True)
    for word in re.split('[；;，,、/]',r['interfaces']):
        if any(word.strip().upper()==(v['kind']+' '+k).upper() for k,v in specified.items()):continue
        if word.strip() and not re.fullmatch(r'(?:CAN(?:-FD)?|I2C|IIC|OLED|LED|显示屏|USB-C|USB|TYPE-C|SPI|UART|RS-?485|编码器|温湿度传感器|电机驱动接口|按键|蜂鸣器|蓝牙|WIFI|无)',word.strip(),re.I):
            issue('接口未完整覆盖 · '+word.strip()[:90],True)
    if not used and not F:issue('没有可自动规划的外设，需补充接口定义。',True)
    if r['extra']:issue('人工复核其他约束 · '+r['extra'][:240],True)
    if r['materials']:issue('物料裁决需要核实，未自动删除原始行 · '+r['materials'][:180],True)
    # Bind source rows once. Never claim a generic value is an exact part match.
    for src in d['bom']:
        mpn=src['model'].strip()
        qty=src['quantity'].strip()
        amt=int(qty) if re.fullmatch('[1-9][0-9]{0,5}',qty) else 0
        ref=src['ref']
        if not amt:issue('用量无效，未计入 '+(ref or mpn),True)
        key=re.sub(r'\s','',mpn.upper())
        target=next((x for x in parts if (x['model'].upper()==key or
            x['group']==core and x['model']==model and key==cpu or
            x['model']=='RS-03K4701FT' and key in ('4.7K','4K7','4.7KΩ') and src['package']=='0603')
            and x.get('matched',0)+amt<=x['units'] and amt),None)
        if target:
            if target['group']==core and (esp and re.search('QFN|LQFP|BGA',src['package'],re.I)
                    or stm and src['package'].upper().replace('-','') not in ('LQFP64','','待确认')):
                issue('原单主控封装与候选不匹配，请先核实料号。',True)
            target['matched']=target.get('matched',0)+amt
            target['ref']=', '.join(filter(None,[target['ref'],ref]))
            if not target.get('source'):target['source']=[]
            target['source'].append(src)
            if key!=target['model'].upper() or src['package'] in ('','待确认'):
                issue((ref or mpn)+' 按系列或参数暂配 '+target['model']+'，需要核实封装和完整料号。')
            continue
        driver=key=='DRV8874' and '电机' in F
        name='电机' if driver else '客户物料'
        if not driver:
            group(name,'原单保留，需核实用途和重复计价')
            issue((ref or mpn)+' 尚未绑定模块，请核查原单及重复用量。',True)
        add(name,mpn or '型号待定',1280 if driver and amt else None,amt,
            'TI · 海外' if driver else '待核',src['package'],ref,sku='客户/'+mpn+'/'+src['package'])
        parts[-1]['source']=[src]
    # A requested part with no model must remain unpriced and unconnected.
    # Merge by exact identity with existing BOM rows; no default quantity.
    for code,sensor in specified.items():
        existing=[x for x in parts if x['model'].strip().upper()==code]
        if existing and all(x['group']=='温湿度' for x in existing):continue
        loc=' '.join([sensor['source'],sensor['at']]).strip()
        detail=sensor['kind']+' · '+loc+' · 未核实接口、供电及用量'
        if not existing:
            group('指定传感器','保留客户型号，待补充规格书及用量')
            add('指定传感器',code,None,0,note=detail,sku='指定传感器/'+code)
            existing=[parts[-1]]
        for x in existing:
            x['requestedSensor']=sensor
        issue(sensor['kind']+' '+code+' 尚未建模，未计入电源负载。请核对型号、用量、供电和接口。来源 '+loc,True)
    for warning in d['cautions']:issue(warning,'只有一个位号' in warning)
    for g in list(groups):
        if g not in (power,core,'USB-C','电机','客户物料','指定传感器'):
            link(power,'3V3 / GND · 复核',g)
    if not esp and not stm:issue('无法计算未知主控的电源负载。',True)
    if rated and load>rated*1000:issue('逻辑负载假设超过当前稳压器额定输出。',True)
    if r['current']:
        m=re.fullmatch(r'(?:(峰值|持续|额定|最大|上限)\s*)?(\d+(?:\.\d+)?)\s*(m?A)',r['current'],re.I)
        if m and float(m[2])*(1 if m[3].upper()=='MA' else 1000)*lo<load*3.3:
            issue('即使按理想转换估算，输入电流也不足以覆盖当前逻辑负载假设。',True)
        if not m or m[1]=='峰值':issue('尚缺连续供电能力，峰值不能代替持续电流。')
    else:issue('未给出输入电流，无法核实供电余量。')
    if st['origin']=='仅限国产' and any('大陆' not in x['brand'] for x in parts):
        issue('存在海外或品牌信息不完整的条目，无法满足仅限国产。',True)
    if '电机' in F and not any(x['model'].upper()=='DRV8874' for x in parts):
        issue('暂未确认完整电机驱动型号。',True)
    if st['origin']=='国产优先' and any('海外' in x['brand'] for x in parts):
        issue('存在海外候选，国产优先未覆盖全部物料，需逐项核对替代料。')
    if domestic and '温湿度' in F and not fixed:issue('国产偏好已用于传感器候选，指定主控和原单不自动替换。')
    if d['normalized']['board_mm']:issue('按原尺寸和安装约束保留，未校验实物占位与布线可行性。')
    known=sum(x['subtotal'] or 0 for x in parts)
    need(known*st['qty']<=9007199254740991,'批次金额超出可精确显示范围，请减少数量或核实单价')
    missing=sum(x['subtotal'] is None or not x['units'] for x in parts)
    batch=known*st['qty']
    budget=st['budget']
    margin=(budget[0]-(batch if budget[1] else known)) if budget is not None and not missing else None
    if margin is not None and margin<0:issue('当前物料估算超出预算。')
    if missing:issue('有未计价或用量待定条目，金额仅为已知部分。')
    if r['budget'] and budget is None:issue('原预算无法按人民币同口径比较，未折算汇率。')
    return dict(title=NAMES[tier],groups=groups,lines=parts,wires=links,pins=list(pins.values()),issues=alerts,
                flags=sorted(F),logicMa=load,regulatorA=rated,estimate=known,batch=batch,missing=missing,margin=margin,
                state='BLOCKED' if any(x['level']=='BLOCK' for x in alerts) else 'REVIEW',
                originCount=sum('大陆' in x['brand'] for x in parts))


def run(body):
    d=body.get('design')
    history=body.get('history',[])
    if 'saved' in body:
        saved=body['saved']
        need(type(saved)==dict and saved['schema']==SCHEMA and saved['release'] is False and
             saved['digest']==file_digest(saved['design'],saved['history']),'方案校验失败，请选择原始文件')
        d=saved['design'];history=saved['history']
    r=check_source(d)
    st=project_state(r,d,history)
    if 'edit' in body:
        edit=body['edit']
        if isinstance(edit,dict):
            ids={x['sku'] for i in range(3) for x in proposal(d,r,st,i)['lines']}
            need(edit.get('sku') in ids,'价格条目不在当前方案')
        history=history+[edit]
        st=project_state(r,d,history)
    plans=[proposal(d,r,st,i) for i in range(3)]
    result=dict(schema=SCHEMA,release=False,approvedForFabrication=False,readyForAutomaticRouting=False,
        design=d,history=history,digest=file_digest(d,history),quoteStatus='INCOMPLETE',state=st,
        alternatives=plans,selected=plans[st['tier']]['title'],currency='CNY',moneyUnit='fen',
        disclaimer='候选架构与功能连接，未核验封装、完整负载或 DRC。金额为可改的规划假设，仅计物料，不含税运、PCB、装配及采购阶梯。')
    import json
    need(len(json.dumps(result,ensure_ascii=False).encode('utf8'))<=23000000,'方案过大，请精简原资料再保存')
    return dict(plan=result)
