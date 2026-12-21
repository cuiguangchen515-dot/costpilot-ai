"""Freeze measured land coordinates only. Never load a finished board."""
import sexpdata as sx,json,hashlib
from pathlib import Path
lib=Path('/usr/share/kicad/footprints')
out={}
def freeze(name,mod):
    path=lib/(mod+'.kicad_mod')
    fp=sx.loads(path.read_text())
    row=[]
    for v in fp:
        if type(v)!=list or str(v[0])!='pad':continue
        assert str(v[2])=='smd'
        props={str(k[0]):k[1:] for k in v if type(k)==list}
        x,y,*angle=props['at'];w,h=props['size']
        assert not angle or angle[0]%180==0
        row.append([int(v[1]),x,-y,w,h])
    out[name]=dict(source=mod,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),pads=sorted(row))
for n in [2,3,4,7]:freeze('J'+str(n),f'Connector_PinHeader_2.54mm.pretty/PinHeader_1x0{n}_P2.54mm_Vertical_SMD_Pin1Left')
freeze('SO14','Package_SO.pretty/SOIC-14_3.9x8.7mm_P1.27mm')
freeze('SOT5','Package_TO_SOT_SMD.pretty/SOT-23-5')
freeze('R','Resistor_SMD.pretty/R_0603_1608Metric')
freeze('C','Capacitor_SMD.pretty/C_0603_1608Metric')
freeze('C8','Capacitor_SMD.pretty/C_0805_2012Metric')
freeze('LED','LED_SMD.pretty/LED_0603_1608Metric')
freeze('LDO','Package_TO_SOT_SMD.pretty/SOT-223')
freeze('SO8','Package_SO.pretty/SOIC-8_3.9x4.9mm_P1.27mm')
Path('lands.json').write_text(json.dumps(out,indent=2))
