"""Local adapter for the unmodified Stage 7/8 generators and quotation engine."""
from pathlib import Path
import hashlib,json,sys,tempfile,base64,subprocess,math,secrets,os
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path[:0]=[str(ROOT/'scripts'/p) for p in ('stage89','stage8','stage7')]
import bridge89 as bridge
from generate import generate as original_generate, specs
from variants import variant
from web73 import attrs
from extract import items,docs,unique
from gate import page
from audit84 import expected
from verify import check
from audit7 import pins
from check87 import children

SIMPLE={q['id']:q for q in specs}
LABEL={'LDO':'LDO 稳压','RC':'RC 低通','LED':'红色 LED 限流','TIMER':'NE555 振荡',
       'AMP':'同相运放','MCU':'ATtiny84A 最小系统','BUS':'LM75B + 24LC32A + PCA9536',
       'NODE':'ATtiny84A + LM75B + 24LC32A + PCA9536 + MCP3008','ADC':'MCP3008 八路 ADC'}
PROFILES=json.loads((ROOT/'scripts/stage89/profiles.json').read_bytes())
def selections():
    result={n:[dict(q)] for n,q in SIMPLE.items()}
    for name,row in PROFILES.items():
        if name=='LDO2':continue
        b=row['board']
        result.setdefault(name[:-1],[]).append(dict(id=name[:-1],vin=3.3,width=b['width'],height=b['height'],layers=int(name[-1])))
    return result
CATALOG=selections()
FIELDS={'id':'电路族','vin':'输入电压 V','vout':'输出电压 V','mA':'负载或目标电流 mA','hz':'目标频率 Hz','gain':'增益倍数',
        'signal':'输入信号幅值 V','clock':'时钟来源','interface':'编程接口','vf':'LED 正向压降 V','width':'板宽 mm','height':'板高 mm',
        'layers':'铜层数','count':'报价套数'}
def result(status,**kw):return dict(status=status,release=False,**kw)
def missing(keys):
    return result('NEEDS_INPUT',missing=list(keys),question='请补充或澄清'+'、'.join(FIELDS.get(k,k) for k in keys)+'。')
def unsupported(code):return result('UNSUPPORTED',reason=code)
def list_circuits():
    return result('OK',circuits=[dict(id=n,label=LABEL[n],profiles=q,quote=n in SIMPLE,
        limits='3.3 V 转 1.8 V，0 < mA ≤ 50，32 × 20 mm' if n=='LDO' else '仅所列参考规格') for n,q in CATALOG.items()],
        units=FIELDS,quoteCoverage=dict(supported=list(SIMPLE),unavailable=sorted(set(CATALOG)-set(SIMPLE)),
            outside='QUOTE_INCOMPLETE',basis='仅三档物料价，需本地价格表和套数。各档尺寸与限制单列。'),
        scope='双层基础电路；多层板仅列出的模块组合。示例数值不能用于补全。')
def schema(tool):
    if tool=='list_circuits':return dict(type='object',properties={},additionalProperties=False)
    props={'id':dict(type='string',enum=list(CATALOG))}
    for key in FIELDS:
        if key in ('id','count'):continue
        p={'description':FIELDS[key],'type':'number'}
        if key in ('interface','clock'):p.update(type='string',enum=['ISP' if key=='interface' else 'internal'])
        if key=='layers':p.update(type='integer',enum=[4,6])
        props[key]=p
    if tool=='cost_tiers':props['count']=dict(type='integer',minimum=1,maximum=9999)
    return dict(type='object',properties=props,required=['id'],additionalProperties=False)
def validate(q):
    if type(q)!=dict:return result('INVALID_SCHEMA',reason='OBJECT_REQUIRED')
    if 'id' not in q:return missing(['id']) if not (set(q)-set(FIELDS)) else result('INVALID_SCHEMA',reason='EXTRA_FIELD')
    n=q['id']
    if type(n)!=str:return result('INVALID_SCHEMA',reason='ID_TYPE')
    if n not in CATALOG:return unsupported('CIRCUIT')
    ref=CATALOG[n][0]
    if set(q)-set(ref):return result('INVALID_SCHEMA',reason='EXTRA_FIELD')
    for k,v in q.items():
        if type(ref[k])==str:
            if type(v)!=str:return result('INVALID_SCHEMA',reason='TYPE_'+k)
            if v!=ref[k]:return unsupported('MODE_'+k)
        elif type(v) not in (float,int) or abs(v)>1000000 or not math.isfinite(v) or (k=='layers' and type(v)!=int):
            return result('INVALID_SCHEMA',reason='NUMBER_'+k)
        elif v<=0:return unsupported('RANGE_'+k)
    if not any(all(v==r[k] or (n=='LDO' and k=='mA' and 0<v<=50) for k,v in q.items()) for r in CATALOG[n]):
        return unsupported('NO_QUALIFIED_NATIVE_PROFILE')
    absent=[k for k in ref if k not in q]
    if absent:return missing(absent)
    if n in SIMPLE:
        try:
            board=original_generate(q)
            standard=variant(n,'standard')
            check(board['parts']==standard['parts'],'CHANGED_PARTS')
        except ValueError as e:return unsupported(str(e))
        metrics=board['metrics']
    else:metrics={'layers':q['layers'],'modules':LABEL[n]}
    return result('VALID',parameters=q,metrics=metrics)
def cost_tiers(q,prices=None,*,_edits=None,_demo=False):
    if type(q)!=dict:return result('INVALID_SCHEMA',reason='OBJECT_REQUIRED')
    if type(q.get('id'))==str and q['id'] not in SIMPLE:
        return result('QUOTE_INCOMPLETE',reason='NO_COST_TIERS',rows=[])
    count=q.get('count')
    design={k:v for k,v in q.items() if k!='count'}
    valid=validate(design)
    if valid['status']=='UNSUPPORTED':
        return result('QUOTE_INCOMPLETE',reason='NO_QUOTED_PROFILE',rows=[])
    if valid['status']!='VALID':return valid

    if count is None:return missing(['count'])
    if type(count)!=int or not 1<=count<=9999:return result('INVALID_SCHEMA',reason='COUNT')
    for t in ('direct','standard','guard'):variant(q['id'],t)
    p={} if prices is None else prices
    if type(p)!=dict or set(p)-{'prices','rules','wire','asOf','source'} or type(p.get('wire',False))!=bool:
        return result('INVALID_PRICE_BOOK')
    try:
        from datetime import date
        source=p.get('source','USER_INPUT' if p.get('prices') else 'NONE')
        if not isinstance(source,str) or not source.strip() or len(source)>120 or not source.isprintable():
            return result('INVALID_PRICE_BOOK')
        when=p.get('asOf')
        if when is not None and (not isinstance(when,str) or date.fromisoformat(when).isoformat()!=when):
            return result('INVALID_PRICE_BOOK')
        # Only the explicit, server-built demo may price generic placeholders.
        # A local file's label or a supplier-like value must never unlock them.
        offers=p.get('prices',{})
        if type(offers)!=dict:return result('INVALID_PRICE_BOOK')
        if not _demo:
            offers={k:v for k,v in offers.items() if isinstance(k,str) and k.startswith('C')
                    and k[1:].isascii() and k[1:].isdigit()}
        payload=json.dumps(dict(id=q['id'],count=count,prices=offers,rules=p.get('rules',{}),wire=p.get('wire',False),edits=_edits))
        run=subprocess.run(['node',str(HERE/'quote.cjs')],input=payload.encode(),capture_output=True,timeout=15,env={k:v for k,v in os.environ.items() if k.upper() in ("PATH","SYSTEMROOT","TEMP","TMP","HOME")})
        if run.returncode:return result('INVALID_PRICE_BOOK')
        output=json.loads(run.stdout)
        rows=output['rows']
        comparison=output['comparison']
        if comparison.get('optimizationEligible') is not False or comparison.get('allowPurchase') is not False:
            return result('UNVERIFIED_COMPARISON')
    except ValueError:return result('INVALID_PRICE_BOOK')
    except (OSError,subprocess.TimeoutExpired):return result('QUOTE_ENGINE_UNAVAILABLE')
    for r in rows:
        r['unboundRefs']=sorted(ref for item in r['items'] if item['supplier'].startswith('待绑定/')
                                    for ref in item['refs'])
        r['sameDimensions']=r['width']==q['width'] and r['height']==q['height']
        if not r['sameDimensions']:r['block'].append('候选尺寸与指定尺寸不同')
    return result('QUOTE_INCOMPLETE' if any(r['totalCNY'] is None for r in rows) else 'ESTIMATED',
        parameters=q,rows=rows,comparison=comparison,priceSource=source,priceAsOf=when or 'UNKNOWN',
        scope='方案差异。三档金额仅为估算，时效未核验，禁止据此下单。未含 PCB 制造、装配、运费。仅均衡版可生成。')
def pin_map(board):
    components=unique((v['parentId'],v['value']) for _,v in items(board,'ATTR') if v.get('key')=='Designator')
    return unique((components[x[1]]+'.'+x[2],v['padNet']) for key,v in items(board,'PAD_NET') for x in [json.loads(key)])
def audit(path,want):
    doc=docs(path);pc=bridge.pcb_of(doc);table=attrs(pc)
    check(pin_map(pc)==want,'PIN_MAP')
    refs={k.split('.')[0] for k in want}
    check(set(table)==refs,'REFS')
    sch=page(doc)
    import rc_sheet
    if rc_sheet.active(doc):
        rc_sheet.audit(doc)
    fields=[children(sch,i) for i,_ in items(sch,'COMPONENT')]
    src=unique((a['Designator'],a) for a in fields if a.get('Designator') in refs)
    channels=set()
    for ref,(comp,a) in table.items():
        x=src[ref]
        check(x['Unique ID']==comp['attrs']['Unique ID'] and x['Device']==a['Device'],'SOURCE_ID')
        ch=comp['attrs']['Channel ID']
        check(ch and ch not in channels,'CHANNEL');channels.add(ch)
        check(('SYMBOL',x['Symbol']) in doc and ('FOOTPRINT',a['Footprint']) in doc,'LIB')
    check(items(pc,'POUR') and not items(pc,'POURED'),'FILL_CACHE')
    return dict(parts=len(table),pins=len(want),nets=len(set(want.values())),tracks=len(items(pc,'LINE')),
                vias=len(items(pc,'VIA')),pours=len(items(pc,'POUR')),channels=len(channels))
OUTPUT_VERSION='S9.9'


def sync_new_frame(doc,title,*,verify=False):
    """Keep generated non-RC sheets in sync. Never stamp legacy or archived RC sheets."""
    heads=[v['value'] for _,v in items(page(doc),'TEXT')
           if v.get('value','').startswith('COSTPILOT    /    '+OUTPUT_VERSION+'    /    ')]
    if not heads:
        return False
    check(len(heads)==1,'AMBIGUOUS_FRAME')
    from rc_sheet import frame
    sheet,symbol,device=frame(doc)
    for k,val in [('File',title),('Rev',OUTPUT_VERSION),('Title',heads[0].split('    /    ')[-1])]:
        for obj,field,want in [(sheet[k],'value',val),(symbol[k],'value',val),(device,k,' '+val)]:
            if verify:
                check(obj[field]==want,'FRAME_DRIFT_'+k)
            else:
                obj[field]=want
    return True


def restore_frame(before,back,title):
    old=next(v['title'] for _,v in items(page(before),'META'))
    if sync_new_frame(before,old,verify=True):
        check(sync_new_frame(back,title,verify=True),'FRAME_REMOVED')
        sync_new_frame(back,old)

def _materialize(q,target,*,organized=False):
    # Stamp only the new output. The original templates and prior releases are unchanged.
    with tempfile.TemporaryDirectory() as tmp:
        source=Path(tmp)/target.name
        counts=_template(q,source)
        data=docs(source)
        heading,=[v for _,v in items(page(data),'TEXT') if v.get('value','').startswith('COSTPILOT    /    ')]
        prefix,old,label=heading['value'].split('    /    ')
        check(old in {'S07','S8.6','S8.7'},'UNEXPECTED_TEMPLATE_HEADING')
        if q['id']=='RC':
            import rc_sheet
            rc_sheet.layout(data,target.stem)
        else:
            heading['value']='    /    '.join([prefix,OUTPUT_VERSION,label])
            sync_new_frame(data,target.stem)
        if organized and q['id'] in ('ADC','NODE'):
            from acquisition18 import organize_main
            organize_main(data,q['id'])
        bridge.encode(source,data,target)
        check(docs(target)==data,'VERSION_READBACK')
        return counts

def _template(q,target):
    n=q['id']
    if n in SIMPLE and n!='LDO':
        template=HERE/'templates'/('CP73_'+n+'_NATIVE.epro2')
        data=docs(template)
        board=original_generate(q)
        manifest=json.loads((HERE/'templates'/'source.json').read_bytes())
        check(bridge.sha(template)==manifest[n]['sha256'] and q==manifest[n]['request'],'TEMPLATE_MISMATCH')
        want=expected(board)
        check(want==pins(n),'S7_MAP')
        for (kind,_),rows in data.items():
            if kind in ('BOARD','SCH','PCB','SCH_PAGE'):
                for _,v in items(rows,'META'):v['title']=target.stem
        bridge.encode(template,data,target)
    else:
        name='LDO2' if n=='LDO' else n+str(q['layers'])
        b,_,asset,bindings,d=bridge.model(name)
        if name in ('BUS4','BUS6','NODE4','NODE6'):
            from clean89 import coverage
            updated=bridge.read(bridge.UI/'clean89.json')[name]['traces']
            check(coverage(d['traces'])==coverage(updated),'TRACE_COVERAGE')
            d['traces']=updated
        d['traces']=[dict(row,points=[u,v]) for row in d['traces'] for u,v in zip(row['points'],row['points'][1:])]
        want=expected(d['board'])
        if n=='LDO':check(want==expected(original_generate(q)),'LDO_NATIVE_MAP')
        template=target.parent/asset['file']
        template.write_bytes(base64.b64decode(asset['zip']))
        bridge.patch(template,target,d,bindings)
    return audit(target,want)
def _write_validated(q,out,valid):
    title='CPAI1_'+q['id']+str(q.get('layers',''))+'_'+secrets.token_hex(5)
    with tempfile.TemporaryDirectory() as tmp:
        project=Path(tmp)/(title+'.epro2')
        counts=_materialize(q,project,organized=True)
        content=project.read_bytes()
    out=Path(out);out.mkdir(exist_ok=True,parents=True)
    with (out/project.name).open('xb') as f:f.write(content)
    return result('GENERATED',parameters=q,file=project.name,sha256=hashlib.sha256(content).hexdigest(),metrics=valid['metrics'],
                  counts=counts,nativeDRC='NOT_RUN',requiresRepour=True,mode='QUALIFIED_TEMPLATE')
