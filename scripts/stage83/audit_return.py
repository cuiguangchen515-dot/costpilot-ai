"""Recheck S8.2 originals. An eNet without schematic evidence cannot clear the gate."""
from pathlib import Path
import sys,hashlib,json,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage82'))
from bridge import check,sha,docs,unique,items,parts,check_symbols,net_profile,reference,pair,inspect,dump
from web72 import audit
from openpyxl import load_workbook

def bom(file,b):
    book=load_workbook(file,read_only=True,data_only=False)
    check(len(book.worksheets)==1,'BOM_SHEETS')
    header,*rows=list(book.active.values);book.close()
    check(len(set(header))==len(header),'BOM_HEADER')
    expected={p['ref']:p for p in b['parts']};got={}
    for v in rows:
        if not any(v):continue
        a=dict(zip(header,v));refs=[s.strip() for s in a['Designator'].split(',')]
        check(len(refs)==a['Quantity'],'BOM_QUANTITY')
        for r in refs:
            p=expected[r]
            check(r not in got and a['Value']==p['mpn'] and a['Supplier']==p['supplier'],'BOM_ITEM '+r)
            check(a['Footprint']=='CostPilot:'+p['footprint'],'BOM_FOOTPRINT '+r)
            check(a['Comment'] in (p['mpn'],'Stage7_LDO_'+r),'BOM_COMMENT '+r)
            check(not a['Manufacturer Part'] or a['Manufacturer Part']==p['mpn'],'BOM_MPN '+r)
            got[r]=dict(value=a['Value'],include=a.get('Add into BOM') or 'UNKNOWN',convert=a.get('Convert to PCB') or 'UNKNOWN')
    check(set(got)==set(expected),'BOM_COVERAGE')
    return got

def page(path):
    doc,=[rows for (t,_),rows in docs(path).items() if t=='SCH_PAGE']
    return unique(((t,i),v) for t,i,v in doc)

def audit_all(ref,ret):
    out={}
    for t,step in [('standard','raw'),('standard','review'),('direct','raw'),('direct','review'),('guard','raw')]:
        f=ret/t/step;folder=ref/t/'LDO';pro=f/'after.epro2';net=f/'after.enet'
        b=json.loads((folder/'routes.json').read_bytes())['board']
        pin,dnp=reference(folder,'LDO',t)
        evidence=net_profile(net)
        trace=pair(f,'LDO',t,step=='raw')
        linked=check_symbols(pro,net)
        a=audit('LDO',folder,pro,net,pin_map=pin)
        check(a['netCheck']=='MATCH' and not [e for e in a['issues'] if not e.endswith('_SYMBOL')],'DATA_DRIFT')
        table=bom(f/'bom.xlsx',b);en=parts(net)
        for r,row in table.items():
            check(row['include'] in ('UNKNOWN',en[r]['Add into BOM']),'BOM_ENET '+r)
            check(row['convert'] in ('UNKNOWN',en[r]['Convert to PCB']),'PCB_ENET '+r)
        check(page(pro)==page(f/'before.epro2'),'PAGE_CHANGED')
        if step=='review':
            check(page(pro)==page(ret/t/'raw'/'after.epro2'),'RAW_SCH_DRIFT')
        try:
            gate=inspect(folder,'LDO',t,pro,net)
            decision=gate['decision'];reasons=gate['issues']
        except ValueError as e:
            decision='BLOCKED';reasons=[str(e)]
        check(decision=='BLOCKED','UNEXPECTED_CLEARANCE')
        out[t+'/'+step]=dict(pair=trace,symbolLinks=linked,enet=evidence,netCheck=a['netCheck'],
              enetSHA=sha(net),pins=len(pin),tvspins={k:v for k,v in pin.items() if k.startswith('TVS')},
              rawFileIssues=a['issues'],bom=table,bomSHA=sha(f/'bom.xlsx'),
              expectedDNP=sorted(dnp),dnpIndependentEvidence='UNKNOWN',gate=decision,reasons=reasons,
              nativeDRC='UNKNOWN',release=False)
        print(t,step,evidence['profile'],len(pin),'pads and',len(linked),'references MATCH',decision)
    return out
if __name__=='__main__':
    ref,ret,dest=map(Path,sys.argv[1:])
    dest.write_text(json.dumps(audit_all(ref,ret),indent=2,ensure_ascii=False),encoding='utf-8')
