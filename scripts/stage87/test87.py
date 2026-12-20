"""Local-only mutation tests and comparison of actual wire endpoints to the KiCad source."""
from batch87 import *
import re,tempfile,copy,shutil
def cross(d,raw):
    s=(raw/'review.kicad_sch').read_text()
    groups=re.findall(r'\(wire \(pts \(xy (\S+) (\S+?)\) \(xy (\S+) (\S+?)\)\) .*?\(label "(\w+)"',s)
    sch=page(d)
    labels=unique((v['parentId'],v['value']) for _,v in items(sch,'ATTR') if v['key']=='NET')
    actual=Counter((*[round(v[k],4) for k in ('startX','startY','endX','endY')],labels[v['lineGroup']]) for _,v in items(sch,'LINE'))
    want=Counter((*[round(float(q)/.254,4) for q in a[:4]],a[4]) for a in groups)
    check(actual==want and len(groups)==s.count('(wire (pts '),'KICAD_SHEET')
    return len(groups)
def tests(base,ref,ret):
    total=0
    for n in CASES:
        verify87(base,n)
        row=read(base/'registry.json')['cases'][n]
        project=base/'projects'/('CP87_'+n+'.epro2')
        doc=docs(project);d=read(base/'proof'/n/'routes.json');a=row['bindings']
        checked=cross(doc,ref/'proof'/n)
        def reject(label,mutate):
            nonlocal total
            data=copy.deepcopy(doc)
            mutate(data)
            try:
                geometry(data,d,a,filled=False)
                sheet(data,d,a)
            except (ValueError,KeyError):
                total+=1;return
            raise AssertionError('FALSE PASS '+label)
        def swap(data):
            tags=[v for _,v in items(page(data),'ATTR') if v['key']=='NET']
            x=tags[0];y=next(r for r in tags if r['value']!=x['value'])
            x['value'],y['value']=y['value'],x['value']
        reject('swapped labels, same histogram',swap)
        reject('disconnected',lambda x:items(page(x),'LINE')[0][1].update(startX=10))
        reject('symbol pin',lambda x:items(x['SYMBOL',a['J1']['Symbol']],'PIN')[0][1].update(x=0))
        reject('pin type',lambda x:next(v for i,v in items(x['SYMBOL',a['J1']['Symbol']],'ATTR') if v['key']=='Pin Type').update(value='IN'))
        reject('missing source',lambda x:items(page(x),'COMPONENT')[1][1]['attrs'].pop('Unique ID'))
        reject('BOM off',lambda x:items(x['DEVICE',a['J1']['Device']],'META')[0][1]['attributes'].update({'Add into BOM':'no'}))
        reject('fake channel',lambda x:items(x['DEVICE',a['J1']['Device']],'META')[0][1]['attributes'].update({'Channel ID':'bad'}))
        reject('duplicate channel',lambda x:items(pcb_of(x),'COMPONENT')[1][1]['attrs'].update({'Channel ID':a['J1']['Channel ID']}))
        reject('pad',lambda x:items(pcb_of(x),'PAD_NET')[0][1].update(padNet='/VCC'))
        reject('via',lambda x:items(pcb_of(x),'VIA')[0][1].update(holeDiameter=1))
        reject('layer',lambda x:items(pcb_of(x),'LINE')[0][1].update(layerId=17))
        reject('silk',lambda x:next(v for _,v in items(pcb_of(x),'ATTR') if v['key']=='Designator').update(valueVisible=False))
        reject('copper',lambda x:items(pcb_of(x),'POUR')[0][1].update(netName='BAD'))
        reject('outline',lambda x:items(pcb_of(x),'POLY')[0][1]['path'].__setitem__(3,0))
        reject('extra fill',lambda x:pcb_of(x).append(('POURED','["POURED","old"]',{'pourFill':[]})))
        reject('mirrored',lambda x:items(page(x),'COMPONENT')[1][1].update(isMirror=True))
        print(n,checked,'KiCad wire/label matches, 16 mutations rejected')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for name in CASES:
            folder=root/name;folder.mkdir()
            src=ret/('NODE'+name[-1])
            for file in ('before.epro2','after.epro2','schematic.enet','bom.xlsx'):shutil.copyfile(src/file,folder/file)
        r=batch(base,root)
        for k,v in r['groups'].items():
            check(v['decision']=='BLOCKED' and any('CASE_TITLE' in s for s in v['issues']) and
                  any('OLD_PROJECT' in s for s in v['issues']) and 'PIN_NET' in v['issues'],'REPLAY '+k)
            total+=1
    print(total,'negative controls passed. No web execution. release=false')
if __name__=='__main__':tests(*map(Path,sys.argv[1:]))
