"""Review-only land patterns in mm. No PCB, routing, stencil or production approval."""
from collections import Counter
from copy import deepcopy
from core_tools import items
from intake_files import need

# Dimensions and limitations are recorded in product/intake/SCHEMATIC.md.
# A land has a pin name, centre, size and optional hole length/diameter.
def pattern(a):
    if 'lands' in a:return a['package'],a['lands']
    value=a['value']
    ref=a['ref'].rstrip('0123456789')
    def pair(name,dx,w,h):
        return name,[(1,-dx,0,w,h),(2,dx,0,w,h)]
    if value=='ESP32-S3-WROOM-1':
        pads=[]
        for i in range(14):
            y=5.26-1.27*i
            pads.extend([(1+i,-8.75,y,1.5,.9),(40-i,8.75,y,1.5,.9)])
        pads.extend((15+i,-6.985+1.27*i,-12.5,.9,1.5) for i in range(12))
        # The nine exposed lands share electrical pin 41. No vias generated.
        pads.extend((41,-1.5+1.4*i,-2.46+1.4*j,.9,.9)
                    for i in (-1,0,1) for j in (-1,0,1))
        return 'ESP32S3_WROOM1_41',pads
    if value=='USB4125':
        pads=[(k,x,0,w,1.2) for k,x,w in [('B12',-2.75,.8),('B9',-1.52,.76),
               ('A5',-.5,.7),('B5',.5,.7),('A9',1.52,.76),('A12',2.75,.8)]]
        pads.extend(('SH',x,y,1.1,1.7,1.2,.6) for x in (-4.32,4.32) for y in (-.08,-3.88))
        return 'GCT_USB4125_6_SH',pads
    if value=='AHT20':
        return 'AHT20_3X3_P1',[(i+1,-1,1-i,.8,.5) for i in range(3)]+[
                                 (6-i,1,1-i,.8,.5) for i in range(3)]
    if value=='TPS62160 DGK':
        return 'DGK8_P065',[(i+1,-2.2,.975-.65*i,1.4,.45) for i in range(4)]+[
                           (8-i,2.2,.975-.65*i,1.4,.45) for i in range(4)]
    if value=='SY8089AAC':
        return 'SOT23_5',[(i+1,-1.3,.95-.95*i,1.1,.6) for i in range(3)]+[
                          (4,1.3,-.95,1.1,.6),(5,1.3,.95,1.1,.6)]
    if ref=='Q':
        return 'SOT23_GSD',[(1,-1.3,.95,1.1,.6),(2,-1.3,-.95,1.1,.6),(3,1.3,0,1.1,.6)]
    if ref=='J':
        n=len(a['pins'])
        return 'HDR_254_1X'+str(n),[(i+1,(i-(n-1)/2)*2.54,0,1.7,1.7,1,1) for i in range(n)]
    if ref=='BZ':return 'BUZZER_P76',[(1,-3.8,0,2,2,1,1),(2,3.8,0,2,2,1,1)]
    if ref=='SW':return pair('TACT_2P_3X4',2.1,1.2,1.6)
    if ref=='L':return pair('IND_4X4',1.65,1.4,3.5)
    if ref=='F':return pair('PTC_1206',1.45,1.3,1.8)
    if ref=='D' and value!='KT-0603R':return pair('SOD123_K1',1.65,1.1,1.3)
    if ref=='C' and value in ('10u','22u'):return pair('C_0805',.95,1,1.35)
    if ref in ('R','C','D'):return pair(ref+'_0603',.825,.8,.95)
    need(False,'无候选封装 · '+a['ref'])


def nc_reason(a,p):
    if p['net']:return ''
    label=p['label']
    if a['value']=='ESP32-S3-WROOM-1' and label.startswith('IO'):return '本方案未分配的 IO，复核启动与存储限制'
    if a['value']=='AHT20' and label=='NC':return '器件 NC 脚'
    if a['value']=='TPS62160 DGK' and label=='PG':return '未使用电源良好输出'
    need(False,'未解释的开路 · '+a['ref']+'.'+p['num'])


def prepare(parts):
    for a in parts:
        name,pads=pattern(a)
        need({str(p[0]) for p in pads}=={p['num'] for p in a['pins']},'引脚与封装不匹配')
        a.update(package='CP_R1_'+name,landCount=len(pads),packageStatus='REVIEW')
        for p in a['pins']:p['ncReason']=nc_reason(a,p)


def mil(x):return round(x/0.0254,5)


def land(v):
    n,x,y,w,h,*drill=v
    slot=bool(drill and drill[0]!=drill[1])
    return dict(num=str(n),centerX=mil(x),centerY=mil(y),layerId=12 if drill else 1,
                plated=True,padAngle=0,relativeAngle=90 if slot else 0,
                defaultPad=dict(padType='RECT',width=mil(w),height=mil(h),radius=0),
                hole=dict(holeType='SLOT' if slot else 'ROUND',width=mil(drill[0]) if drill else 0,
                          height=mil(drill[1]) if drill else 0))


def footprint(base,a):
    rows=deepcopy([r for r in base if r[0] not in ('PAD','POLY')])
    title='CostPilot:'+a['package']
    items(rows,'META')[0][1]['title']=title
    pads=pattern(a)[1]
    x=mil(max(abs(p[1])+p[3]/2 for p in pads)+.35)
    y=mil(max(abs(p[2])+p[4]/2 for p in pads)+.35)
    if 'lands' not in a and a['value']=='ESP32-S3-WROOM-1':y=mil(13.4)
    if 'lands' not in a and a['ref'].startswith('BZ'):y=mil(6.5);x=mil(6.5)
    for _,attr in items(rows,'ATTR'):
        if attr['key']=='Name':attr['value']=title
        if attr['key']=='Designator':attr.update(value=a['ref'].rstrip('0123456789')+'?',y=y+mil(.75))
    for i,poly in items(base,'POLY'):
        rows.append(('POLY',i,dict(poly,path=[-x,y,'L',x,y,x,-y,-x,-y,-x,y])))
    sample=items(base,'PAD')[0][1]
    for j,p in enumerate(pads,4):
        rows.append(('PAD','ie'+str(j),dict(sample,zIndex=j,**land(p))))
    return rows


def check_binding(doc,a,dev,fields):
    fid=dev.get('Footprint')
    need(fid and fields.get('Footprint')==fid and ('FOOTPRINT',fid) in doc,'封装引用缺失 · '+a['ref'])
    rows=doc['FOOTPRINT',fid]
    name='CostPilot:'+a['package']
    need(items(rows,'META')[0][1]['title']==name and dev.get('Origin Footprint')==name,
         '封装名称变化 · '+a['ref'])
    def signature(v):
        p,h=v['defaultPad'],v['hole']
        return (v['num'],v['layerId'],p['padType'],h['holeType'],v['plated'],
                *[round(x,4) for x in (v['centerX'],v['centerY'],p['width'],p['height'],
                   h['width'],h['height'],v['padAngle'],v['relativeAngle'],
                   v.get('padOffsetX',0),v.get('padOffsetY',0))])
    actual=Counter(signature(v) for _,v in items(rows,'PAD'))
    expected=Counter(signature(land(p)) for p in pattern(a)[1])
    need(actual==expected,'焊盘编号、尺寸或坐标不一致 · '+a['ref'])
