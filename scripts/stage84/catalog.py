"""Index installed KiCad names. A pin-number match is only a lookup hint."""
import re,sys,json
from pathlib import Path
def index(base,out):
    fps={}
    for p in sorted((base/'footprints').glob('*.pretty/*.kicad_mod')):
        nums=set(re.findall(r'\(pad "([^"]+)" ',p.read_text(errors='replace')))
        fps[p.parent.stem+':'+p.stem]=nums
    libs=[];records=[]
    for p in sorted((base/'symbols').glob('*.kicad_sym')):
        lib=p.stem
        raw=p.read_text(errors='replace')
        unit={}
        for body in raw.split('\n\t(symbol "')[1:]:
            name=body.split('"')[0]
            parent=re.search(r'\(extends "([^"]+)"',body)
            land=re.search(r'\(property "Footprint" "([^"]*)"',body)
            pins=set(re.findall(r'\(number "([^"]+)"',body))
            unit[name]=(parent[1] if parent else '',land[1] if land else None,pins)
        if not unit:continue
        libs.append(lib)
        for name in sorted(unit):
            ancestor,fp,pins=unit[name];seen=set()
            while ancestor in unit and ancestor not in seen:
                seen.add(ancestor);ancestor,l,ps=unit[ancestor]
                if fp is None:fp=l
                if not pins:pins=ps
            if not pins:continue
            status=0 if not fp else 1 if fp not in fps else 2 if fps[fp]!=pins else 3
            records.append([len(libs)-1,name,len(pins),fp or '',status])
    data=dict(libraries=libs,footprints=len(fps),records=records)
    print(len(libs),len(fps),len(records),sum(r[-1]==3 for r in records))
    out.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
if __name__=='__main__':index(*map(Path,sys.argv[1:]))
