"""Schematic-only drafts. Each component owns its actual pins or named logical terminals.
No package association is implied. Rebuild all decisions from the confirmed plan.
"""
from collections import defaultdict
from intake_files import need
import re

ESP = ('GND 3V3 EN IO4 IO5 IO6 IO7 IO15 IO16 IO17 IO18 IO8 IO19 IO20 IO3 IO46 '
       'IO9 IO10 IO11 IO12 IO13 IO14 IO21 IO47 IO48 IO45 IO0 IO35 IO36 IO37 IO38 '
       'IO39 IO40 IO41 IO42 RXD0 TXD0 IO2 IO1 GND GND').split()
FLAGS = {'I2C','温湿度','OLED','USB','TYPE-C','LED','蜂鸣器','按键','UART','SPI','WIFI','蓝牙'}


def compose(plan):
    st=plan['state']
    v=plan['alternatives'][st['tier']]
    blocks=[i['text'] for i in v['issues'] if i['level']=='BLOCK']
    need(not blocks,'当前方案有阻断项。'+' '.join(blocks[:5]))
    need(not v['missing'],'仍有用量或型号未定的条目。')
    flags=set(v['flags'])
    need(not flags-FLAGS,'尚无原理图库的外设组 · '+'、'.join(sorted(flags-FLAGS)))
    models={i['model'] for i in v['lines']}
    need('ESP32-S3-WROOM-1' in models,'本版仅支持 ESP32-S3-WROOM-1 模组，未替换指定主控。')
    need(st['vin'] in ([5,5],[3.3,3.3]),'仅支持固定 5 V 或外部稳压 3.3 V 输入。')
    need(st['tier']!=2,'高可靠性优先档的监测和防护电路尚未建模。请保留原方案，或另选低成本、均衡档评审。')
    need('温湿度' not in flags or 'AHT20' in models,'此版温湿度传感器仅支持 AHT20。')
    protected=st['tier']==1
    need(not (protected and st['vin'][0]==3.3),'外部 3.3 V 的均衡档保护压降待核对，仅支持低成本直供草案。')
    gpio={p['pin'].replace('GPIO','IO'):p['signal'] for p in v['pins']}
    need(len(gpio)==len(v['pins']) and set(gpio)<=set(ESP),'GPIO 与模组引脚不符。')
    need(not set(gpio)&{'IO0','IO3','IO45','IO46','IO19','IO20','IO35','IO36','IO37'},
         '所选 GPIO 与启动、存储或下载功能冲突。')
    parts=[]
    notes=['已绑定评审用候选封装，尚未核准。标号、接口顺序和外围初值须对照最终器件复核。',
           '原方案按功能包估算。展开后的元件未逐项核价，禁止直接按此采购或投板。',
           '复核启动配置、供电峰值、天线净空、下载口电平和 ESD 防护。未用引脚保持悬空供复核。']
    def part(col,ref,value,labels,nets,kind='block',numbers=None):
        labels=labels.split()
        nets=nets.split()
        nums=numbers.split() if numbers else [str(i+1) for i in range(len(labels))]
        need(len(nums)==len(labels)==len(nets) and len(set(nums))==len(nums),'符号管脚定义异常')
        pins=[dict(num=n,label=l,net=s if s!='-' else '') for n,l,s in zip(nums,labels,nets)]
        parts.append(dict(col=col,ref=ref,value=value,kind=kind,pins=pins))
    def pair(col,ref,value,a,b):
        part(col,ref,value,'1 2',a+' '+b,'cap' if ref[0]=='C' else 'res')
    usb=bool(flags&{'USB','TYPE-C'})
    supply='V33' if st['vin'][0]==3.3 else 'VBUS' if protected else 'VIN'
    if usb:
        part(0,'J1','USB4125','GND VBUS CC1 CC2 VBUS GND SH',
             'GND '+supply+' CC1 CC2 '+supply+' GND GND',numbers='A12 A9 A5 B5 B9 B12 SH')
        pair(0,'R7','5.1k','CC1','GND')
        pair(0,'R8','5.1k','CC2','GND')
        notes.append('USB-C 按 GCT USB4125 候选图样，4 个外壳焊脚共用 SH 接地，适配板厚及槽孔待核。仅取电，无数据或 PD，须确认插座触点、外壳地、浪涌和源端可供电流。')
    else:
        part(0,'J1','DC IN','IN GND',supply+' GND')
    if protected:
        part(0,'F1','PTC TBD','IN OUT','VBUS FUSED')
        part(0,'D1','SCHOTTKY TBD','K A','VIN FUSED')
        notes.append('均衡档增加自恢复保险丝和串联防反二极管。需校核压降、发热及保持电流。')
    if supply!='V33':
        if protected:
            need('TPS62160' in models,'电源型号与档位不符')
            part(0,'U2','TPS62160 DGK','PGND VIN EN AGND FB VOS SW PG','GND VIN VIN GND FB V33 LX -')
        else:
            need('SY8089' in models,'电源型号与档位不符')
            part(0,'U2','SY8089AAC','EN GND LX IN FB','VIN GND LX VIN FB')
        pair(0,'C1','10u','VIN','GND')
        part(0,'L1','2.2uH' if protected else '1uH','1 2','LX V33')
        pair(0,'R3','750k' if protected else '90k','V33','FB')
        pair(0,'R4','240k' if protected else '20k','FB','GND')
        pair(0,'C2','22u','V33','GND')
        notes.append('降压目标 3.3 V。复核反馈容差、输入去耦、有效容量、饱和电流、极限工况与环路稳定性。')
    else:
        notes.append('外部 3.3 V 直接供电，禁止接 5 V。需复核电源精度与纹波。')
    rails={'GND':'GND','3V3':'V33','EN':'EN','IO0':'BOOT','TXD0':'TX0','RXD0':'RX0'}
    part(1,'U1','ESP32-S3-WROOM-1',' '.join(ESP),' '.join(rails.get(n,gpio.get(n,'-')) for n in ESP))
    pair(1,'C3','10u','V33','GND')
    pair(1,'C4','100n','V33','GND')
    pair(1,'R5','10k','V33','EN')
    pair(1,'C5','1u','EN','GND')
    pair(1,'R6','10k','V33','BOOT')
    part(1,'SW1','RESET','1 2','EN GND')
    part(1,'SW2','BOOT','1 2','BOOT GND')
    part(1,'J2','UART0 3V3 LOGIC','TX RX GND','TX0 RX0 GND')
    if flags&{'I2C','温湿度','OLED'}:
        pair(2,'R1','4.7k','V33','SDA')
        pair(2,'R2','4.7k','V33','SCL')
        if '温湿度' in flags:
            part(2,'U3','AHT20','NC VDD SCL SDA GND NC','- V33 SCL SDA GND -')
            pair(2,'C6','10u','V33','GND')
        if 'OLED' in flags:
            part(2,'J3','OLED I2C','GND VCC SCL SDA','GND V33 SCL SDA')
        if not flags&{'温湿度','OLED'}:
            part(2,'J4','I2C','GND VCC SCL SDA','GND V33 SCL SDA')
        notes.append('核对 I2C 地址、上拉并联值及总线电容。J3 如有安装，先确认 OLED 排针顺序和电压。')
    if 'UART' in flags:part(2,'J5','UART 3V3 LOGIC','TX RX GND','TX RX GND')
    if 'SPI' in flags:part(2,'J6','SPI 3V3 LOGIC','CS SCK MOSI MISO GND','CS SCK MOSI MISO GND')
    if 'LED' in flags:
        pair(3,'R9','1k','LED','LED_A')
        part(3,'D2','KT-0603R','K A','GND LED_A')
    if '按键' in flags:
        pair(3,'R10','10k','V33','KEY')
        part(3,'SW3','KEY','1 2','KEY GND')
    if '蜂鸣器' in flags:
        pair(3,'R11','100R','BEEP','GATE')
        pair(3,'R12','100k','GATE','GND')
        part(3,'Q1','NMOS TBD','G S D','GATE GND BZ_N')
        part(3,'BZ1','ACTIVE 3V3','POS NEG','V33 BZ_N')
        part(3,'D3','CLAMP TBD','K A','V33 BZ_N')
        notes.append('蜂鸣器采用低侧开关草案。需确认蜂鸣器类型、电流、钳位需求及 MOS 管栅压与管脚。')
    # Preserve confirmed designators before constructing the netlist.
    refs={'ESP32-S3-WROOM-1':['U1'],'RS-03K4701FT':['R1','R2'],'AHT20':['U3'],
          'SY8089':['U2'],'TPS62160':['U2'],'KT-0603R':['D2'],'RS-03K1001FT':['R9']}
    rename={}
    for row in v['lines']:
        offset=0
        for src in row.get('source',[]):
            keys=refs.get(row['model'],[])
            need('matched' in row and offset<int(row['units']) and offset<len(keys),
                 '客户物料未绑定符号 · '+src['model'])
            code=src['ref'].strip().upper()
            if code:
                need(src['quantity']=='1' and re.fullmatch(keys[offset][0]+r'[1-9][0-9]{0,4}',code),
                     '请逐个核实客户位号与用量 · '+code)
                rename[keys[offset]]=code
            offset+=int(src['quantity'])
    need(len(set(rename.values()))==len(rename),'客户位号重复')
    reserved=set(rename.values())
    for a in parts:
        ref=a['ref']
        if ref in rename:
            a['ref']=rename[ref]
        elif ref in reserved:
            a['ref']=next(ref[0]+str(i) for i in range(100,300) if ref[0]+str(i) not in reserved)
            reserved.add(a['ref'])
    nets=defaultdict(list)
    for a in parts:
        for pin in a['pins']:
            if pin['net']:nets[pin['net']].append(a['ref']+'.'+pin['num'])
    need(all(len(ids)>1 for ids in nets.values()) and set(gpio.values())<=set(nets),'存在孤立网络，停止导出。')
    need(len({p['ref'] for p in parts})==len(parts),'位号重复')
    return parts,dict(sorted(nets.items())),notes
