"""Build the read-only parts browser from the locked native profiles; never assign an inferred ID."""
import sys,json
from pathlib import Path
from tempfile import TemporaryDirectory
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'brain'))
import engineering as e
import core_tools as c

def library():
    rows={}
    def add(part,profile,ref,source):
        key=(part['Value'],part['Supplier'],part['Nominal'],part['Origin Footprint'],source)
        rows.setdefault(key,{}).setdefault(profile,[]).append(ref)
    for family,profiles in c.CATALOG.items():
        for q in profiles:
            profile=family+str(q.get('layers',''))
            with TemporaryDirectory() as tmp:
                p=Path(tmp)/('CPAI1_'+profile+'_catalog.epro2')
                e.check(c.validate(q)['status']=='VALID','VALIDATE')
                c._materialize(q,p)
                doc=c.docs(p)
            for ref in sorted(c.attrs(c.bridge.pcb_of(doc))):
                part=e.slot(doc,ref)[0]
                add(part,profile,ref,'模板')
                if family=='RC' and ref=='C1':
                    add(dict(part,**e.c5_part()),profile,ref,'候选')
                if family in ('ADC','NODE') and ref=='C10':
                    from channels14 import bank
                    lookup=bank(doc)
                    for v in [lookup['15NF'],lookup['0603B103K500NT']]:
                        add(dict(part,**v),profile,'C10–C17','候选')
    return [dict(model=m,code=s,nominal=n,footprint=f,source=t,uses=u)
            for (m,s,n,f,t),u in sorted(rows.items())]

if __name__=='__main__':
    rows=library()
    blob=(json.dumps(rows,ensure_ascii=False,indent=2)+'\n').encode()
    path=ROOT/'frontend/src/studio/parts14.json'
    if sys.argv[1:]==['--write']:path.write_bytes(blob)
    else:e.check(path.read_bytes().replace(b'\r\n',b'\n')==blob,'PARTS_DRIFT')
    print(len(rows),'entries',len({row['code'] for row in rows if row['code']!='UNBOUND'}),'distinct supplier IDs')
