"""Offline review suggestions only. Never write supplier approvals or prices."""
# group, package key, label, MPN, catalog ID, product page
ITEMS = [
    ('R','0603','100R','ACD03K1000FT','C347051','323729'),
    ('R','0603','360R','RS-03K3600FT','C136585','147901'),
    ('R','0603','1k','ACD03K1001FT','C347052','323730'),
    ('R','0603','4.7k','RS-03K4701FT','C116693','117947'),
    ('R','0603','5.1k','RS-03K5101FT','C156350','167695'),
    ('R','0603','10k','0603WAF1002T5E','C25804','26547'),
    ('R','0603','20k','AECR0603F20K0K9','C328347','308249'),
    ('R','0603','100k','RS-03K1003FT','C115320','116568'),
    ('R','0603','240k','RMS06FT2403','C209084','210119'),
    ('R','0603','750k','RTT037503FTP','C103809','105024'),
    ('R','0603','NTC10k-B3435','ANTC1608-103F3435FA','C52155403','54965660'),
    ('C','0603','100n','CGA0603X7R104K160JT','C6119883','7062589'),
    ('C','0603','1u','TCC0603X7R105K160CT','C380327','352732'),
    ('C','0805','10u','TCC0805X5R106K100FT','C380331','352736'),
    ('C','0805','22u','TCC0805X5R226K100FT','C380336','352741'),
    ('J','HDR3','UART0 3V3 LOGIC','XY-PZ254V-11-03P','C53200685','56228065'),
    ('J','HDR4','OLED I2C','PZ254V-11-04P','C2691448','2801085'),
    ('J','GCT_USB4125_6_SH','USB4125','USB4125-GF-A','C3151650','3712352'),
    ('U','DGK8_P065','TPS62160 DGK','TPS62160DGKR','C60726','61778'),
    ('U','SOT23_5','SY8089AAC','SY8089AAC','C5187495','5860741'),
    ('U','AHT20','AHT20-F','AHT20-F','C3012622','3517691'),
]

# Review hints never enter a sourcing form. An unresolved suffix / TBD needs
# explicit requirements before even counting it as a candidate.
REVIEW = {
 ('SW','TACT_2P_3X4','RESET'):('CANDIDATE','TS342A2P-WZ','C557591','580410','无定位柱，复核 4.2 mm 焊盘中心距、按压方向与高度'),
 ('L','IND_4X4','2.2uH'):('CANDIDATE','CYNR4020-2.2UH','C54431901','57761875','±30%，额定 1.85 A，Isat 3.4 A。复核容差、纹波和热降额'),
 ('L','IND_4X4','1uH'):('CANDIDATE','LSDND4040MKT1R0MM','C5185852','5856072','±20%，额定 4.5 A，Isat 5 A。复核推荐电感范围、磁饱和及高度'),
 ('BZ','BUZZER_P76','ACTIVE 3V3'):('CANDIDATE','GMD12075YB-3V2700','C252938','247874','有源，工作 2–5 V，脚距 7.6 mm。复核极性、30 mA 负载和续流'),
 ('R','R_0603','90k'):('CANDIDATE','PVHT0603E9002BGTA','C4197882','4768290','Vishay 非国产备选，90 kΩ ±0.1%。复核成本与供货，不替换为 90.9 kΩ'),
 ('U','ESP32S3_WROOM1_41','ESP32-S3-WROOM-1'):('NEEDS_SPEC','ESP32-S3-WROOM-1-N8R8','C2913201','3198299','仅作对照，须确定 Flash、PSRAM 后缀与 IO35–37 占用，复核天线净空'),
 ('D','SOD123_K1','SCHOTTKY TBD'):('NEEDS_SPEC','B5819W','C84034','85202','仅作对照，输入防反。确认最大电流、热降额、压降与极性'),
 ('D','SOD123_K1','CLAMP TBD'):('NEEDS_SPEC','B5819W','C84034','85202','仅作对照，蜂鸣器续流。待确认是否需要以及反压、脉冲和极性'),
 ('F','PTC_1206','PTC TBD'):('NEEDS_SPEC','SMD1206-100/16N','C49073022','51445795','仅作对照，1 A 保持、2 A 动作。待确认浪涌、保护目标及温度降额'),
 ('Q','SOT23_GSD','NMOS TBD'):('NEEDS_SPEC','AO3400A','C20917','21629','仅作对照，AOS 非国产优先。待确认驱动电压、G/S/D、负载和热余量')
}
REVIEW['SW','TACT_2P_3X4','BOOT']=REVIEW['SW','TACT_2P_3X4','RESET']

def suggest(a):
    ref,value,pkg=a['ref'],a['value'],a['package']
    result=dict(ref=ref,value=value,package=pkg,approved=False,status='UNBOUND',mpn='',code='',url='')
    result.update(reference='',referenceCode='',referenceUrl='',review='核对数据手册、封装、引脚和额定值')
    group=ref[0]
    key=ref.rstrip('0123456789'),pkg.removeprefix('CP_R1_'),value
    if key==('Q','GEN_SOT23','NMOS-GSD'):
        if [p.get('label') for p in a.get('pins',[])]==['G','S','D']:
            return dict(result,status='CANDIDATE',mpn='CJK3400A',code='C96627',
                        url='https://item.szlcsc.com/97832.html',
                        review='手册 1G/2S/3D。核对焊盘、门压、负载和温升。仿真使用通用模型。')
        return dict(result,status='NEEDS_SPEC',review='需显式确认 1G/2S/3D')
    if key==('J','GEN_HDR10','CP-PNDTI'):
        return dict(result,status='CANDIDATE',mpn='PZ254V-11-10P',code='C492409',
                    url='https://item.szlcsc.com/502965.html',review='复核 2.54 mm 直排、插合高度、孔径及方向')
    if pkg.startswith('CP_R1_') and key in REVIEW:
        status,mpn,code,page,note=REVIEW[key]
        url='https://item.szlcsc.com/'+page+'.html'
        if status=='NEEDS_SPEC':
            return dict(result,status=status,reference=mpn,referenceCode=code,referenceUrl=url,review=note)
        return dict(result,status=status,mpn=mpn,code=code,url=url,review=note)
    for kind,shape,label,mpn,code,page in ITEMS:
        if group!=kind:
            continue
        legacy={'HDR3':'HDR_254_1X3','HDR4':'HDR_254_1X4'}.get(shape,shape)
        if kind in 'RC':
            legacy=kind+'_'+shape
        if pkg not in ('GEN_'+shape,'CP_R1_'+legacy):
            continue
        if value not in (label,mpn) and not (kind=='J' and shape in ('HDR3','HDR4') and pkg.startswith('GEN_')):
            continue
        return dict(result,status='CANDIDATE',mpn=mpn,code=code,url='https://item.szlcsc.com/'+page+'.html')
    if value=='AHT20' and group=='U' and pkg in ('GEN_AHT20','CP_R1_AHT20_3X3_P1'):
        result.update(status='LIFECYCLE_HOLD',mpn='AHT20',code='C503357',review='停售。不得直接替换 AHT20-F，需独立复核封装和脚序')
    return result

def audit(parts):
    rows=[suggest(p) for p in parts]
    return dict(rows=rows,candidates=sum(a['status']=='CANDIDATE' for a in rows),approved=0,total=len(rows))

def columns(a):
    r=suggest(a)
    return [r[k] for k in ('status','mpn','code','url','reference','referenceCode','referenceUrl','review')]
