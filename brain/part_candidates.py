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

def suggest(a):
    ref,value,pkg=a['ref'],a['value'],a['package']
    result=dict(ref=ref,value=value,package=pkg,approved=False,status='UNBOUND',mpn='',code='',url='')
    group=ref[0]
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
        result.update(status='LIFECYCLE_HOLD',mpn='AHT20',code='C503357')
    return result

def audit(parts):
    rows=[suggest(p) for p in parts]
    return dict(rows=rows,candidates=sum(a['status']=='CANDIDATE' for a in rows),approved=0,total=len(rows))

def columns(a):
    r=suggest(a)
    return [r[k] for k in ('status','mpn','code','url')]
