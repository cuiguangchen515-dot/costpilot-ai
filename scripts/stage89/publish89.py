"""Publish verified KiCad + EPRO2 pairs. Reread both archives, including zone geometry from the new KiCad export."""
import math
from clean89 import dedup, coverage
from bridge89 import *
sys.path.insert(0,str(ASSETS.parent/"stage84"))
from publish import polygons


def asset(path, digest):
    check(sha(path)==digest,'BAD_ASSET_HASH')
    return dict(file=path.name,sha256=digest,zip=base64.b64encode(path.read_bytes()).decode())


def inspect(n,path):
    b,files,tmpl,bindings,d=model(n)
    key='CP84_'+n+'.kicad_pcb'
    root=parse(files[key])
    rows=extract(root,d)
    planned,changes,_,_=dedup(rows)
    if not changes:
        check(not path.exists(),'UNEXPECTED_PROJECT')
        return None
    report=read(path/'report.json')
    check(report['drc']==[0,0] and not report['release'] and report['nativeDRC']=='NOT_RUN','REPORT')
    kicad,=path.glob('*.zip')
    native,=path.glob('*.epro2')
    with zipfile.ZipFile(kicad) as z:
        check(z.testzip() is None and sorted(z.namelist())==sorted(files),'ARCHIVE')
        check(all(z.read(k)==v for k,v in files.items() if k!=key),'INPUT_FILE_CHANGE')
        raw=z.read(key)
    revised=parse(raw)
    check(fixed(root)==fixed(revised),'NON_TRACK')
    traces=extract(revised,d)
    check(counter(traces)==counter(planned) and coverage(rows)==coverage(traces),'COPPER_CHANGE')
    check(not dedup(traces)[1],'RESIDUAL_DUPLICATE')
    d['traces']=traces
    doc=docs(native)
    check(geometry(doc,d,bindings,filled=False)==report['geometry'],'NATIVE_GEOMETRY')
    sheet(doc,d,bindings)
    check(report['baselineSHA']==b['sha256'] and report['nativeTemplateSHA']==tmpl['sha256'],'INPUT')
    with TemporaryDirectory() as td:
        folder=Path(td)
        (folder/'review.kicad_pcb').write_bytes(raw)
        subprocess.run(['kicad-cli','pcb','export','gerbers','--no-protel-ext','--use-drill-file-origin',
                       '-l',','.join(s['layer'] for s in report['stack']),'-o','cam/','review.kicad_pcb'],
                       cwd=folder,check=True,timeout=90,capture_output=True)
        planes=polygons(folder,report['stack'])
        check(all(bool(v)==bool(s['plane']) for v,s in zip(planes,report['stack'])),'FILLS')
    return dict(name=n,kicad=asset(kicad,report['kicadSHA']),native=asset(native,report['nativeSHA']),
                traces=traces,stack=report['stack'],planes=planes,changes=changes,
                before=len(rows),after=len(traces),redundantMm=round(sum(t['excessMm'] for t in changes),7),
                nativeDRC='NOT_RUN',release=False)


def build(root,dest):
    variants={}
    for n in NAMES:
        row=inspect(n,root/n)
        if row:
            variants[n]=row
            print(n,row['before'],row['after'],row['redundantMm'])
    check(len(variants)==4 and sum(len(v['changes']) for v in variants.values())==5,'CASES')
    dest.write_bytes((json.dumps(variants,separators=(',',':'))+'\n').encode())


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
