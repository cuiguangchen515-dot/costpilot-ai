"""Generate isolated importer experiments from verified S8.4 source + a paired SCH export."""
import sys,re,shutil,zipfile,json
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'stage84'))
from emit import run,cam
from web84 import observe,parts,check,read,sha,expected
from audit84 import checkcase,verifyzip,rename

def change_pcb(text,fields):
    # Standard empty Datasheet is reinserted by KiCad on save. Remove only exact empty blocks at delivery.
    pattern=r'^\t\t\(property "Datasheet" ""\n(?:\t\t\t[^\n]*\n)+\t\t\)\n'
    out,count=re.subn(pattern,'',text,flags=re.M)
    check(count==text.count('(footprint "') and count>0 and '(property "Datasheet"' not in out,'EMPTY_FIELD')
    for ref,value in fields.items():
        check(re.fullmatch(r'\$1ie\d+',value),'CHANNEL_FORMAT')
        key='\t\t(property "Reference" "'+ref+'"\n'
        check(out.count(key)==1,'FOOTPRINT_'+ref)
        prop='\t\t(property "Channel ID" "'+value+'" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 0.8 0.8) (thickness 0.14))))\n'
        where=out.index('\t\t(path "',out.index(key))
        out=out[:where]+prop+out[where:]
    return out

def build(base,ret,out):
    prior=ret/'LDO2'
    report=observe(base,'LDO2',prior)
    check(report['issues']==['ATTRIBUTE_DIFF'] and report['evidence']['netCheck']=='MATCH','BASE_LDO')
    ch={r:a['Channel ID'] for r,a in parts(prior/'schematic.enet').items()}
    check(len(ch)==len(set(ch.values()))==5,'CALIBRATION')
    rows=[]
    (out/'projects').mkdir(parents=True,exist_ok=False)
    for case in ['LDO2','NODE4','NODE6']:
        p=out/'proof'/case
        shutil.copytree(base/'proof'/case,p)
        d=read(p/'routes.json')
        for f in ['nets.xml','nets.d356','CPL.csv','drc.json','again.json','erc.json','schematic.pdf']:(p/f).unlink()
        shutil.rmtree(p/'cam')
        board=p/'review.kicad_pcb';sch=p/'review.kicad_sch'
        if case!='LDO2':
            # Real component pin roles are unchanged. A bidirectional label describes a net port only.
            text,cnt=re.subn(r'\(label "(\w+)" \(at ',r'(global_label "\1" (shape bidirectional) (at ',sch.read_text())
            check(cnt==len(expected(d['board']))==142,'PORTS')
            sch.write_text(text.replace('S8.4','S8.5'))
            text,cnt=re.subn(r'\(net "/(\w+)"\)',r'(net "\1")',board.read_text())
            check(cnt>=142,'NETS')
            board.write_text(text)
        run(p)
        cam(p)
        origin=board.read_text()
        board.write_text(change_pcb(origin,{}))
        row=checkcase(p,ports=True)
        for name in (['LDO_A','LDO_B'] if case=='LDO2' else [case]):
            stem='CP85_'+name
            file=out/'projects'/(stem+'.zip')
            data=change_pcb(origin,ch if name=='LDO_B' else {})
            board.write_text(data)
            with zipfile.ZipFile(file,'x',8) as z:
                for f in sorted(p.rglob('*')):
                    if f.is_file() and (f.suffix.startswith('.kicad_') or f.name in ['sym-lib-table','fp-lib-table']):
                        dest=f.relative_to(p).as_posix()
                        raw=f.read_bytes()
                        if dest.startswith('review.kicad_'):
                            dest=dest.replace('review.',stem+'.');raw=rename(raw,stem)
                        z.writestr(zipfile.ZipInfo(dest,(2026,12,18,0,0,0)),raw,compress_type=zipfile.ZIP_DEFLATED)
            verifyzip(file,p,True,ports=True)
            rows.append(dict(row,trial=name,file=file.name,sha256=sha(file),sourceSHA=sha(sch)))
            print(name,'OK',flush=True)
        board.write_text(change_pcb(origin,{}))
    (out/'matrix.json').write_text(json.dumps(dict(trials=rows,calibration=ch,sourceEnetSHA=sha(prior/'schematic.enet'),release=False),indent=2))
if __name__=='__main__':build(*map(Path,sys.argv[1:]))
