"""Evidence-only gate. Native DRC and operator steps are never inferred."""
import sys,re,zipfile,json,hashlib
from pathlib import Path
import xml.etree.ElementTree as ET
from collections import Counter
S=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(S/'stage84'),str(S/'stage83')]
from web84 import observe,read,check,sha,docs,pcb_of,items,attrs,parts,unique,expected
from followup import run,fingerprint
GUARD='CP82_LDO_guard_REVIEW.epro2'
DIGEST='6c46fc8945b10cb82904134fc39e0eb67b66761d7c9d52adbaf53534f2fd2a1b'
CASES=('final','LDO_A','LDO_B','NODE4','NODE6')

def xlsx(file):
    # Narrow reader for the single-sheet native JLC export. A formula is not evidence.
    with zipfile.ZipFile(file) as z:
        check(len(z.namelist())==len(set(z.namelist())) and sum(a.file_size for a in z.infolist())<16*1024*1024,'BOM_SIZE')
        check([n for n in z.namelist() if n.startswith('xl/worksheets/') and n.endswith('.xml')]==['xl/worksheets/sheet1.xml'],'BOM_SHEETS')
        def text(node):return ''.join(x.text or '' for x in node.iterfind('.//{*}t'))
        strings=[text(i) for i in ET.fromstring(z.read('xl/sharedStrings.xml'))] if 'xl/sharedStrings.xml' in z.namelist() else []
        sheet=ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
        check(sheet.find('.//{*}f') is None,'BOM_FORMULA')
        rows=[]
        for row in sheet.findall('.//{*}row'):
            record={}
            for c in row.findall('{*}c'):
                k=re.fullmatch(r'([A-Z]+)\d+',c.get('r')).group(1)
                check(k not in record,'BOM_CELL')
                v=c.findtext('{*}v','')
                if c.get('t')=='s':
                    check(v.isdigit(),'BOM_INDEX')
                    v=strings[int(v)]
                elif c.get('t')=='inlineStr':v=text(c)
                record[k]=v
            if any(record.values()):rows.append(record)
        hdr=rows.pop(0)
        check(len(set(hdr.values()))==len(hdr),'BOM_HEADER')
        return [{key:r.get(k,'') for k,key in hdr.items()} for r in rows]

def bom(file,board,enet):
    want={a['ref']:a for a in board['parts']}
    found=set()
    for row in xlsx(file):
        refs=[s.strip() for s in row['Designator'].split(',')]
        check(len(refs)==int(row['Quantity']),'BOM_QUANTITY')
        for r in refs:
            check(r in want and r not in found,'EXTRA_OR_DUPLICATE_BOM '+r)
            p=want[r];a=enet[r]
            check(row['Value']==a['Value']==p['mpn'] and row['Supplier']==p['supplier'],'BOM_PART '+r)
            check(row['Footprint']=='CostPilot:'+p['footprint'] and row['Comment']==a['Name'],'BOM_BINDING '+r)
            check(row.get('Manufacturer Part','') in ('',p['mpn']),'BOM_MPN '+r)
            check(row['Convert to PCB']==row['Add into BOM']=='yes','BOM_FLAGS '+r)
            found.add(r)
    check(found==set(want),'BOM_COVERAGE')
    return dict(components=len(found),sha256=sha(file),fileCheck='MATCH')

def page(y):
    one,=[rows for (k,i),rows in y.items() if k=='SCH_PAGE']
    return one

def inspect_pair(f,report,issues,calibration):
    before,after=[docs(f/(x+'.epro2')) for x in ['before','after']]
    for getter,kinds in [(page,['COMPONENT','ATTR','WIRE','LINE']),(pcb_of,['ATTR','LAYER_PHYS','LAYER'])]:
        for kind in kinds:
            if unique(items(getter(before),kind))!=unique(items(getter(after),kind)):
                issues.append('DRIFT_'+getter.__name__+'_'+kind)
    en=parts(f/'schematic.enet');pcb=attrs(pcb_of(after))
    report['projectHash']=fingerprint(f/'schematic.enet')
    report['globalSymbols']=sorted(v['title'] for (k,i),d in after.items() if k=='SYMBOL'
                                  for _,v in items(d,'META') if v['title'].startswith('g_'))
    if 'g_passive' in report['globalSymbols'] and report['trial']!='final':issues.append('G_PASSIVE')
    sch={}
    sheet=page(after)
    for i,c in items(sheet,'COMPONENT'):
        a=unique((v['key'],v.get('value')) for _,v in items(sheet,'ATTR') if v.get('parentId')==i)
        ref=a.get('Designator')
        if ref in en:
            check(ref not in sch,'DUPLICATE_REF')
            sch[ref]=a
    check(set(sch)==set(en),'SCH_REFS')
    raw=read(f/'schematic.enet')
    check(all(k and k==v['props']['Unique ID'] for k,v in raw['components'].items()),'ENET_UID')
    channels={}
    for r,a in en.items():
        c,t=pcb[r]
        if not (sch[r].get('Device')==a['Device'] and sch[r].get('Unique ID')==a['Unique ID'] and sch[r].get('Symbol')==a['Symbol']):
            issues.append('SCH_BINDING '+r)
        ch=c.get('attrs',{}).get('Channel ID')
        custom=t.get('Channel ID')
        channels[r]=dict(source=a.get('Channel ID'),native=ch,property=custom,observed84=calibration.get(r),
                         datasheet='Datasheet' in t)
        if custom is not None:issues.append('CUSTOM_CHANNEL_FIELD '+r)
        if ch!=a.get('Channel ID') or not ch:issues.append('CHANNEL_DIFF '+r)
        if t.get('Device')!=a.get('Device') or t.get('Footprint')!=a.get('Footprint'):issues.append('LINK_DIFF '+r)
    report['channelRows']=channels
    report['nativeChannelMatches']=sum(bool(q['source']) and q['source']==q['native'] for q in channels.values())
    report['datasheetCount']=sum(q['datasheet'] for q in channels.values())

def evaluate(base,trial,f,legacy=False):
    out=dict(trial=trial,issues=[],decision='BLOCKED',nativeDRC='UNKNOWN',release=False)
    issues=out['issues']
    def attempt(label,fn):
        try:fn()
        except Exception as e:issues.append(label+' '+type(e).__name__+' '+str(e)[:150])
    try:
        cal={}
        if trial=='final':
            previous=base/'guard'/GUARD
            check(sha(previous)==DIGEST,'CANDIDATE_HASH')
            result,status=run(base,'final',f,candidate_path=previous)
            out['candidateGate']=result
            if status:issues.append('GUARD_REVIEW')
            b=read(base/'ref/guard/LDO/routes.json')['board']
        else:
            check(trial in (('LDO2','NODE4','NODE6') if legacy else CASES[1:]),'TRIAL')
            case='LDO2' if trial.startswith('LDO') else trial
            b=read(base/'proof'/case/'routes.json')['board']
            if not legacy and case=='LDO2':cal=read(base/'matrix.json')['calibration']
            r=observe(base,case,f,trial=None if legacy else trial)
            out['importGate']=r
            issues.extend(r['issues'])
            if not legacy:
                if fingerprint(f/'schematic.enet') in read(base/'old-projects.json'):issues.append('REUSED_PROJECT')
        def checkbom():out['bom']=bom(f/'bom.xlsx',b,parts(f/'schematic.enet'))
        attempt('BOM',checkbom)
        attempt('PAIR',lambda:inspect_pair(f,out,issues,cal))
        if not issues:out['decision']='FILES_MATCH_PENDING_WEB_EVIDENCE'
    except Exception as e:issues.append(type(e).__name__+' '+str(e)[:180])
    return out

if __name__=='__main__':
    root=Path(__file__).resolve().parents[2]
    result=evaluate(root,sys.argv[1],Path(sys.argv[2]))
    print(json.dumps(result,indent=2,ensure_ascii=False))
    sys.exit(2 if result['issues'] else 0)
