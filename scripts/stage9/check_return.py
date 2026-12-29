"""S30 R1 supplemental evidence check. Python 3.9+, no upload or writes."""
from pathlib import Path
import hashlib,json,struct,sys,zipfile

def check(root):
    issues=[]
    def require(ok,reason):
        if not ok:issues.append(reason)
    air='quad/airwires.pdf' if (root/'quad/airwires.pdf').exists() else 'quad/airwires.png'
    for name in ('duo/after.epro2','duo/pcb.enet','duo/pcb.png',air):
        path=root/name
        try:
            if name.endswith('epro2'):
                require(hashlib.sha256(path.read_bytes()).hexdigest()!='b36dd402f0be6fbbfdcc6ecb3b5a95e11f918a6fcf0790a9273d11db90d910fd','Original input file, please export from native editor')
                with zipfile.ZipFile(path) as z:
                    require([x for x in z.namelist() if x.endswith('.epru')]==['CP30R1_110_210.epru'],'Wrong epru member')
                    require(z.getinfo('project2.json').file_size<100000,'Unexpected project metadata length')
                    if z.getinfo('project2.json').file_size<100000:
                        require(json.loads(z.read('project2.json'))['title']=='CP30R1_110_210','Wrong project title')
            elif name.endswith('enet'):
                d=json.loads(path.read_bytes())
                c=d['components']
                expected={'J1':['IN1','GND'],'J2':['OUT1','GND'],'J3':['IN2','GND'],'J4':['OUT2','GND'],
                          'R11':['IN1','OUT1'],'C11':['OUT1','GND'],'R21':['IN2','MID2'],
                          'C21':['MID2','GND'],'R22':['MID2','OUT2'],'C22':['OUT2','GND']}
                got={}
                for v in c.values():
                    f=v['props']
                    require(f.get('PCB Layer')=='TopLayer','Expected PCB netlist (TopLayer)')
                    pins=v['pinInfoMap']
                    require(set(pins)=={'1','2'},'Pin count mismatch')
                    got[f['Designator']]=[pins[i]['net'] for i in ('1','2')]
                require(got==expected and len(c)==10,'Wrong duo PCB pin map')
                if d.get('projectId')!='648c1cf4a0054b8ba9bcc7ea2f9ddc7c':
                    require((root/'duo/schematic.enet').is_file(),'New project ID: add its own schematic.enet')
            elif name.endswith('.pdf'):
                raw=path.read_bytes()
                require(raw.startswith(b'%PDF-') and b'%%EOF' in raw[-1024:],'Invalid PDF container')
            else:
                raw=path.read_bytes()
                require(raw[:8]==bytes.fromhex('89504e470d0a1a0a') and raw[12:16]==b'IHDR','Not PNG '+name)
                if name=='duo/pcb.png':
                    require(hashlib.sha256(raw).hexdigest()!='8bc3660fdc3e6e204ed10002758623014435db8eeded149f3c4a4a6ddf54851c','Duplicate quad PCB')
                    w,h=struct.unpack('>II',raw[16:24])
                    require(w>h,'Expected landscape 34 x 22 mm duo export')
        except Exception as exc:issues.append(name+' '+str(exc))
    return list(dict.fromkeys(issues))

if __name__=='__main__':
    problems=check(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent)
    for issue in problems:print('CHECK',issue)
    if problems:sys.exit(1)
    print('STRUCTURE OK. Review actual pictures, project identity and airwire count manually. release=false')
