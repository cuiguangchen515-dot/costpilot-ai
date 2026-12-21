"""Check only derived S88 sample outputs. Never infer original evidence or web DRC."""
import csv
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


def require(flag, tag):
    if not flag:
        raise ValueError(tag)


def unique(rows):
    out = {}
    for k,v in rows:
        require(k not in out,'DUPLICATE_JSON')
        out[k] = v
    return out


def validate(name, data, base):
    if name == '01_review.txt':
        require(data.strip() and data != (base/name).read_bytes(), 'NOT_FILLED')
        return
    if name.endswith('.csv'):
        rows = list(csv.reader(io.StringIO(data.decode('utf-8-sig'))))
        want = sorted([c.get('ref'), c.findtext('value'), c.findtext('footprint')]
                      for c in ET.parse(base/'fixtures/BUS4.xml').findall('./components/comp'))
        require(rows[0]==['Designator','Value','Footprint'] and sorted(rows[1:])==want and len(want)==12,'PARTS')
        return
    d = json.loads(data,object_pairs_hook=unique)
    require(d['release'] is False, 'RELEASE')
    if name=='CostPilot_S88_samples.json':
        counts={'LDO2':12,'NODE4':142,'NODE6':142,'BUS4':49,'BUS6':49,'ADC4':73,'ADC6':73}
        require(d['scope']=='DERIVED_SAMPLES' and len(d['batch'])==7,'SCOPE')
        for g in d['batch']:
            n=g['name']
            require(g['matched']==g['pins']==counts.pop(n) and g['release'] is False and g['nativeDRC']=='UNKNOWN','PINS')
            if n=='ADC6':
                require(g['status']=='BLOCKED' and g['profile']=='PCB_LIKE' and
                        [i['code'] for i in g['issues']]==['SOURCE'],'ADC6_SOURCE')
            else:
                require(g['status']=='MATCH' and not g['issues'] and g['profile']=='SCH_FIELDS_PRESENT','SAMPLE')
        return
    require(d['scope']=='NETLIST_ONLY' and d['nativeDRC']=='UNKNOWN' and d['parts']==d['actualParts']==12
            and d['total']==d['actualPins']==49 and d['profile']=='SCH_FIELDS_PRESENT','SCOPE')
    if name=='wrong.json':
        require(d['enet']=='BUS4_wrong.enet' and d['bindingCheck']=='SAMPLE_FIELDS' and
                d['status']=='BLOCKED' and d['matched']==48 and
                d['issues']==[dict(code='PIN_NET',key='J1.2',want='SDA',got='GND')],'FAULT')
    else:
        require(d['xml']=='BUS4.xml' and d['enet']=='BUS4_ok.enet' and d['bindingCheck']=='NOT_RUN'
                and d['status']=='MATCH' and d['matched']==49 and not d['issues'],'CONTROL')


def run(base):
    folder=base/'return88'
    require(folder.is_dir() and not folder.is_symlink(),'RETURN_FOLDER')
    files={}
    issues=[]
    for name in ('01_review.txt','CostPilot_S88_samples.json','wrong.json','ok.json','Custom_xml_parts.csv'):
        try:
            p=folder/name
            require(p.is_file() and not p.is_symlink() and p.stat().st_size<2_000_000,'MISSING_OR_SIZE')
            files[name]=p.read_bytes()
            validate(name,files[name],base)
        except Exception as err:
            issues.append(name+' '+str(err)[:100])
    report=dict(status='BLOCKED' if issues else 'OUTPUTS_MATCH_REVIEW_NOTES',issues=issues,
                release=False,nativeDRC='UNKNOWN',s87='HISTORY_INCOMPLETE')
    files['check.json']=json.dumps(report,indent=2).encode()
    target=base/'Muse_return_S88.zip'
    with zipfile.ZipFile(target,'x',8) as z:
        for name,data in files.items():
            z.writestr('return88/'+name,data)
    with zipfile.ZipFile(target) as z:
        require(z.testzip() is None and all(z.read('return88/'+k)==v for k,v in files.items()),'CRC')
    print(report)
    print(target.name,len(files),target.stat().st_size,hashlib.sha256(target.read_bytes()).hexdigest())
    return 2 if issues else 0


if __name__=='__main__':
    sys.exit(run(Path(__file__).resolve().parent))
