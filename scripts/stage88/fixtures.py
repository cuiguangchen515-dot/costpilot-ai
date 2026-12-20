"""Create local, explicitly derived teaching fixtures. Never synthesize an ADC6 SCH export."""
from pathlib import Path
import json, sys
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage87r2'))
from review import review, read, check, sha
from current import net_profile, expected
from check87 import review86


def build(old,r86,orig,r1kit,r87,r1,ref,output):
    review86(old,r86)
    review(orig,r1kit,r1)
    root=Path(__file__).resolve().parents[2]/'frontend/src/stage84'
    catalog = read(root/'nativeProjects.json')
    result = {}
    for b in read(root/'examples.json'):
        n=b['name']
        early=n in ('LDO2','NODE4','NODE6')
        base=old if early else orig
        entry=read(base/'registry.json')['cases'][n]
        board=read(base/'proof'/n/'routes.json')['board']
        check(entry['sha256']==catalog[n]['sha256'],'NATIVE_ASSET')
        want=expected(board)
        check(want=={k:v['net'] for k,v in b['pads'].items()},'PADS')
        source=ref/'proof'/n/'nets.xml'
        tree=ET.parse(source)
        rootxml=tree.getroot()
        nets=rootxml.find('nets')
        prefix='' if n=='LDO2' else '/'
        nodes=[(v.get('ref')+'.'+v.get('pin'),a.get('name')) for a in nets for v in a.findall('node')]
        check(len(nodes)==len(want) and dict(nodes)=={k:prefix+v for k,v in want.items()},'XML_NETS')
        compact=ET.Element('export',version='E')
        comps=ET.SubElement(compact,'components')
        refs=entry['bindings']
        footprints={p['ref']:'CostPilot:'+p['footprint'] for p in board['parts']}
        for row in rootxml.findall('./components/comp'):
            r=row.get('ref')
            check(row.findtext('value')==refs[r]['Value'] and row.findtext('footprint')==footprints[r],'XML_BOM')
            item=ET.SubElement(comps,'comp',ref=r)
            for field in ('value','footprint'):
                ET.SubElement(item,field).text=row.findtext(field)
        check(len(comps)==len(refs),'COMPONENT_COUNT')
        compact.append(nets)
        f=(r86 if early else r87 if n=='ADC6' else r1)/n/'schematic.enet'
        profile=net_profile(f)['profile']
        check(profile==('PCB_LIKE' if n=='ADC6' else 'SCH_FIELDS_PRESENT'),'SOURCE_PROFILE')
        subset={}
        for uid,comp in read(f)['components'].items():
            p=comp['props']
            r=p['Designator']
            check(p['Origin Footprint']==footprints[r] and uid==p['Unique ID'],'LINK')
            keys=tuple(refs[r])+('Designator','Origin Footprint','Add into BOM','Convert to PCB')
            data={'props':{k:p[k] for k in keys if k in p},
                  'pinInfoMap':{k:{'net':q['net'],'number':q['number']} for k,q in comp['pinInfoMap'].items()}}
            if 'footprintAttrKeys' in comp:
                data['footprintAttrKeys']=[]
            subset[uid]=data
        check(len(subset)==len(refs),'COVERAGE')
        result[n]=dict(xml=ET.tostring(compact,encoding='unicode'), enet={'components':subset},
                       bindings=refs,source=profile,xmlHash=sha(source),enetHash=sha(f))
        print(n, len(refs), len(want), profile)
    output.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
