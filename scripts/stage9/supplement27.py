"""Compare the S27 browser supplement with the pinned native return. No UI or DRC is launched."""
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image
from accept27 import ROOT, c, native25, need, offline

SUPPLEMENT='bd690d2174fc1cbaa4b37898675c3f9c2b3d0939e7201e524740d58ffe719828'
REFS=('C11','C12','C15','C16')
PROMPT='当前副本已完成通道排版。'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def image(data):
    with Image.open(io.BytesIO(data)) as im:
        need(im.format=='PNG','FORMAT')
        return im.convert('RGB')


def locate(original,zoom):
    need(zoom.size==(1140,900),'CROP_DIMENSIONS')
    patch=zoom.resize((380,300),Image.Resampling.NEAREST)
    need(patch.resize(zoom.size,Image.Resampling.NEAREST).tobytes()==zoom.tobytes(),'ZOOM')
    pos=original.tobytes().find(patch.crop((0,150,380,151)).tobytes())
    need(pos>=0 and pos%3==0,'ROW')
    x,y=pos//3%original.width,pos//3//original.width-150
    need(original.crop((x,y,x+380,y+300)).tobytes()==patch.tobytes(),'ORIGINAL_PIXELS')
    return [x,y,380,300]


def verify(old,supp):
    base=json.loads((ROOT/'evidence99/muse27.json').read_bytes())
    targets={t['case']:t for t in json.loads((ROOT/'evidence99/targets27.json').read_bytes())}
    need(sha(old.read_bytes())==base['returned'] and sha(supp.read_bytes())==SUPPLEMENT,'ARCHIVES')
    cases={}
    with ZipFile(old) as original, ZipFile(supp) as z, TemporaryDirectory() as tmp:
        need(len(z.namelist())==len(set(z.namelist()))==31 and z.testzip() is None,'SUPPLEMENT')
        results=json.loads(z.read('reentry_results.json'))
        need(set(results)==set(targets)==set(base['native']),'CASES')
        for k,t in targets.items():
            prior=base['native'][k]
            origin=prior['origin']
            data=original.read('native/'+k+'/after.epro2')
            bitmap=original.read('native/'+k+'/pcb.png')
            need(sha(bitmap)==prior['files']['pcb.png'],'BOARD_PNG')
            im=image(bitmap)
            rec=results[k]
            prefix=sha(data)[:12]
            need(sha(data)==rec['source_sha256']==origin['sha256'] and
                 rec['source_digest_shown']==prefix and rec['board']==k,'SOURCE')
            need(rec['pads_shown']==origin['pins']==t['pins'] and rec['layers_shown']==int(k[-1])
                 and rec['readability_score']==t['score'],'COUNTS')
            need(all(rec[field] is True for field in ('imported','layout_section','readable_button_visible',
                 'already_layout_prompt')) and rec['prompt_text']==PROMPT,'UI')
            text=z.read(k+'/page_text.txt').decode('utf8')
            v0=re.search('原件 '+prefix+r' · V0 ([0-9a-f]{12})',text)
            need(v0 and k+' · 原生工程编辑副本' in text and PROMPT in text and
                 rec['counts_line'] in text and 'Mock · 本地离线' in text and
                 f"已核对 {origin['pins']} 个焊盘网络。移除 {origin['cacheRemoved']} 个铺铜缓存" in text,'TEXT')
            shots=[image(z.read(k+'/'+n+'.png')) for n in ('reentry','readable_again')]
            # Header content including original and session digests is also inspected visually.
            need(all(s.width==1366 and s.height>2600 for s in shots),'SCREEN_SIZE')
            header=(804,164,1236,241)
            need(shots[0].crop(header).tobytes()==shots[1].crop(header).tobytes(),'SAME_SESSION')
            path=Path(tmp)/(k+'.epro2')
            path.write_bytes(data)
            doc=c.docs(path)
            records=[(key[0],kind,v) for key,rows in doc.items() for kind,_,v in rows
                     if isinstance(v,dict) and v.get('layerId')==3]
            need(all(kind=='ATTR' for _,kind,_ in records),'SILK_PRIMITIVE')
            visible=[v for scope,_,v in records if scope=='PCB' and v.get('valueVisible')]
            need(len(visible)==prior['components'] and all(v['key']=='Designator' for v in visible),'DISPLAY')
            labels=native25.silk(doc)
            crops={}
            for ref in REFS:
                v=labels[ref]
                need(v['layerId']==3 and v['valueVisible'] and round(v['fontSize']*.0254,2)==.90,'LABEL')
                crops[ref]=locate(im,image(z.read(k+'/silk_'+ref+'.png')))
                x,y,_,_=crops[ref]
                scale=im.width/(48 if k.startswith('ADC') else 74)
                need(abs(x+190-v['x']*.0254*scale)<10 and abs(y+150+v['y']*.0254*scale)<10,'POSITION')
            cases[k]=dict(source=sha(data),v0=v0[1],pins=t['pins'],cacheRemoved=origin['cacheRemoved'],
                          layers=int(k[-1]),score=t['score'],imported=True,prompt=PROMPT,
                          pcbAttributes=sum(scope=='PCB' for scope,_,_ in records),allAttributes=len(records),
                          visibleRefs=len(visible),nonAttributeSilk=0,crops=crops)
    return dict(date='2026-12-24',original=base['returned'],supplement=SUPPLEMENT,cases=cases,
                nativeLayerToggle='NOT_DOCUMENTED',lineCause='UNKNOWN',newNativeDRC='NOT_RUN',
                realQuote='INCOMPLETE',verifiedSavingsCNY=None,release=False)


if __name__=='__main__':
    sys.addaudithook(offline)
    report=verify(*map(Path,sys.argv[1:]))
    need(report==json.loads((ROOT/'evidence99/supplement27.json').read_bytes()),'RECEIPT')
    print('MATCH 4 imports, 4 repeat notices, 16 original pixel regions | release=false')
