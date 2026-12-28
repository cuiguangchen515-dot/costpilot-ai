"""Replay the two byte-pinned CP66 returns. Requires Python 3.11+ and PyMuPDF."""
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile
import zipfile
import pymupdf

sys.path.insert(0,str(Path(__file__).resolve().parent))
from review66 import TZ, check66, digest, replay

PIN='bd2dd5c29ac36a0039ec012d4b8f790ddc0bcef9410eebf93fbacacf5e5fdb86'
ROOT=Path(__file__).resolve().parents[2]
# Only this return's 1377 x 791 board rasters, with an unchanged camera.
LAYERS=(('top',1,'顶层',(179,0,0)),('in1',15,'In1.Cu',(54,54,36)),
        ('in2',16,'In2.Cu',(0,45,0)),('bottom',2,'底层',(0,0,90)))


def inspect_layer(raw,layer,label,colour,vias):
    with pymupdf.open(stream=raw,filetype='pdf') as doc:
        meta=doc.metadata
        assert meta['title']=='CP66_MCU_4L | CP66_MCU_4L | 嘉立创EDA(专业版) - V4.1.128'
        time=datetime.strptime(meta['creationDate'],"D:%Y%m%d%H%M%S+00'00'").replace(
            tzinfo=timezone.utc).astimezone(TZ).isoformat()
        text=''.join(doc[0].get_text().split())
        assert '网络(9)' in text and '飞线(0)' in text
        assert text.split('顶层丝印层')[0].endswith(label)
        image,=[i for i in doc[0].get_images() if i[2:4]==(1377,791)]
        pix=pymupdf.Pixmap(doc,image[0])
        assert pix.n==3
        for point in ((300,630),(1060,630)):
            assert pix.pixel(*point)==colour
        pixel_hash=hashlib.sha256(pix.samples).hexdigest()
        copper=check66.a.POWER[layer]
        clear=[]
        for i,(net,x,y) in enumerate(vias):
            cx,cy=184.6+24.49*x,30.5+24.49*y
            # Probe between the annulus and the edge of clearance, allowing
            # for antialiasing, drill symbols, traces and silkscreen.
            dark=sum(max(pix.pixel(round(cx+13.3*math.cos(j*math.pi/16)),
                                   round(cy+13.3*math.sin(j*math.pi/16))))<15 for j in range(32))
            if net!=copper:
                assert dark>=24,(label,i,dark)
                clear.append(i+1)
            else:
                assert dark<=4,(label,i,dark)
        return dict(layer=layer,label=label,net=copper,created=time,viaClearances=clear,
                    pdfSHA256=hashlib.sha256(raw).hexdigest(),imageSHA256=pixel_hash)


def close(original,supplement):
    if not __debug__ or digest(supplement)!=PIN:
        raise ValueError('Use original Muse_return_S66_Layers.zip and Python without -O')
    initial=replay(original)
    assert initial==json.loads((ROOT/'evidence99/review66.json').read_bytes())
    a=check66.a
    with tempfile.TemporaryDirectory() as tmp,zipfile.ZipFile(original) as archive:
        target=Path(tmp)/'after.epro2'
        target.write_bytes(archive.read('costpilot-s66-return/native/after.epro2'))
        assert digest(target)==initial['nativeHashes']['after.epro2']
        pc=a.c.bridge.pcb_of(a.c.docs(target))
        assert a.c.pin_map(pc)==a.m.contract('LED')
        vias=[(v['netName'],round(v['centerX']*.0254,4),round(-v['centerY']*.0254,4))
              for _,v in a.items(pc,'VIA')]
    assert len(vias)==8
    with zipfile.ZipFile(supplement) as z:
        assert z.testzip() is None
        shots=[inspect_layer(z.read('s66-layers/shots/'+key+'.pdf'),layer,label,colour,vias)
               for key,layer,label,colour in LAYERS]
    assert len({s['imageSHA256'] for s in shots})==4
    assert [len(s['viaClearances']) for s in shots]==[3,3,5,3]
    assert all(s['created']>initial['checks']['pcb']['drc_after']['time'] for s in shots)
    return dict(stage='S64-S66',status='PASS',release=False,scope='CP66 MCU LED. Native checks cover 4L only.',
                originalSHA256=initial['returnSHA256'],supplementSHA256=PIN,
                exports=initial['exports'],workbenchViews=initial['workbenchViews'],quotes=initial['quotes'],
                nativeStructure=initial['nativeStructure'],enet=initial['enet'],checks=initial['checks'],
                fills=initial['fills'],layerViews=shots,viaPositionsMM=vias,viaLayerChecks=len(vias)*len(shots),
                visualReview='Layer visibility icons and complete board rasters separately inspected.',
                limitations=['Manufacturing stack not qualified','Incomplete quotes','CSS hover fix pending visual retest'])


if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('close66.py Muse_return_S66.zip Muse_return_S66_Layers.zip')
    print(json.dumps(close(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
