"""Independent consistency checks for four KiCad experiments and the separate native candidate."""
from gate import *
from audit84 import checkcase,verifyzip
import tempfile,shutil
def audit(base,reopen=False):
    meta=read(base/'matrix.json')
    check(meta['release'] is False and [r['trial'] for r in meta['trials']]==list(CASES[1:]),'TRIAL_LIST')
    check(len(meta['calibration'])==len(set(meta['calibration'].values()))==5,'CALIBRATION')
    for row in meta['trials']:
        name=row['trial'];p=base/'proof'/row['name']
        z=base/'projects'/row['file']
        check(z.name=='CP85_'+name+'.zip' and row['sha256']==sha(z) and row['sourceSHA']==sha(p/'review.kicad_sch'),'INPUT_SHA')
        with tempfile.TemporaryDirectory() as tmp:
            local=Path(tmp)/p.name;shutil.copytree(p,local)
            board=local/'review.kicad_pcb'
            original=board.read_text()
            check('property "Datasheet"' not in original and '"Channel ID"' not in original,'BASE_FIELDS')
            if name=='LDO_B':
                with zipfile.ZipFile(z) as packed:text=packed.read(z.stem+'.kicad_pcb').decode()
                matches=re.findall(r'\(property "Reference" "(\w+)".*?\(property "Channel ID" "([^"]+)"',text,re.S)
                check(unique(matches)==meta['calibration'],'CHANNEL_MAPPING')
                plain,count=re.subn(r'^\t\t\(property "Channel ID" "[^"]+" \(at 0 0 0\) \(layer "F.Fab"\) \(hide yes\) \(effects \(font \(size 0.8 0.8\) \(thickness 0.14\)\)\)\)\n','',text,flags=re.M)
                check(count==5 and plain==original,'UNCONTROLLED_CHANGE')
                board.write_text(text)
            with zipfile.ZipFile(z) as packed:
                files={f.relative_to(local).as_posix().replace('review.kicad_',z.stem+'.kicad_') for f in local.rglob('*') if f.is_file() and (f.suffix.startswith('.kicad_') or f.name in ['sym-lib-table','fp-lib-table'])}
                check(set(packed.namelist())==files,'PROJECT_SET')
            actual=checkcase(local,ports=True)
            check(all(row[k]==v for k,v in actual.items()),'MATRIX')
            verifyzip(z,local,reopen,ports=True)
            print(name,'OK',actual['pins'],'pins',actual['layers'],'layers',flush=True)
    candidate=base/'guard'/GUARD
    check(sha(candidate)==DIGEST,'CANDIDATE_SHA')
    pcb=pcb_of(docs(candidate))
    check(not items(pcb,'POURED') and sorted((v['layerId'],v['netName']) for _,v in items(pcb,'POUR'))==[(1,'GND'),(2,'GND')],'GUARD_POURS')
    check(len(items(pcb,'PAD_NET'))==14 and len(attrs(pcb))==6,'GUARD_PARTS')
    print('GUARD input verified, independent test and repour pending. release=false')
if __name__=='__main__':
    audit(Path(sys.argv[1]),'--reopen' in sys.argv)
