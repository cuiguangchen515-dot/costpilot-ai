"""S8.9 bounded route transfer. Only track edits on the seven CP84 layouts."""
from pathlib import Path
from collections import Counter
from tempfile import TemporaryDirectory
import sys, json, io, zipfile, base64, hashlib, re, subprocess, argparse, shutil
import xml.etree.ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage87'))
from compile87 import docs, items, encode, check, read, sha, pcb_of, geometry, sheet, expected
from verify import parse_cu, gerber

UI=Path(__file__).resolve().parents[2]/'frontend/src/stage84'
ASSETS=Path(__file__).resolve().parent
NAMES=('LDO2','BUS4','BUS6','ADC4','ADC6','NODE4','NODE6')
LAYERS={'F.Cu':0,'B.Cu':1,'In2.Cu':2}
TOKEN=re.compile(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+')
NUMBER=re.compile(r'(?:0|[1-9]\d{0,2})(?:\.\d{1,4})?')
UUID=re.compile(r'"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"')


def parse(data):
    check(0<len(data)<=4_000_000,'BOARD_SIZE')
    text=data.decode('utf-8-sig')
    stack=[[]]
    end=0
    for m in TOKEN.finditer(text):
        check(not text[end:m.start()].strip(),'UNPARSED_TOKEN')
        end=m.end()
        v=m[0]
        if v=='(':
            check(len(stack)<64,'DEPTH')
            stack.append([])
        elif v==')':
            check(len(stack)>1 and stack[-1] and isinstance(stack[-1][0],str),'UNBALANCED')
            stack[-2].append(stack.pop())
        else:
            stack[-1].append(v)
    check(not text[end:].strip() and len(stack)==1 and len(stack[0])==1,'ROOT')
    root=stack[0][0]
    check(isinstance(root,list) and root[0]=='kicad_pcb','NOT_PCB')
    return root


def fixed(root):
    out=[]
    for node in root[1:]:
        check(isinstance(node,list),'UNEXPECTED_ATOM')
        if node[0]=='segment':
            continue
        if node[0]=='zone':
            node=[v for v in node if not isinstance(v,list) or v[0]!='filled_polygon']
        out.append(node)
    # KiCad 10 may sort vias by net on save. Keep every full record and its multiplicity.
    return ([v for v in out if v[0]!="via"], Counter(json.dumps(v) for v in out if v[0]=="via"))


def extract(root,d):
    n=d['layers']
    h=d['board']['height']
    w=d['board']['width']
    nets={('' if n==2 else '/')+v:v for v in set(expected(d['board']).values())}
    segs=[]
    used=set()
    for spec in root[1:]:
        if spec[0]!='segment':
            continue
        q={}
        for part in spec[1:]:
            check(isinstance(part,list) and part[0] not in q,'DUPLICATE_FIELD')
            q[part[0]]=part[1:]
        check({k:len(v) for k,v in q.items()}==dict(start=2,end=2,width=1,layer=1,net=1,uuid=1),'SEGMENT_FIELDS')
        uid=q['uuid'][0]
        check(UUID.fullmatch(uid) and uid not in used,'TRACK_ID')
        used.add(uid)
        check(all(NUMBER.fullmatch(x) for x in q['start']+q['end']+q['width']),'COORDINATES')
        layer=LAYERS.get(json.loads(q['layer'][0]))
        check(layer is not None and (layer!=2 or n==6),'ROUTE_LAYER')
        net=json.loads(q['net'][0])
        check(net in nets,'NET_NAME')
        width=float(q['width'][0])
        check(.20<=width<=1,'TRACK_WIDTH')
        def point(k):
            x,y=map(float,q[k])
            check(0<x<w and 0<y<h,'OFF_BOARD')
            return x,round(h-y,4)
        a,b=point('start'),point('end')
        check(a!=b,'ZERO_LENGTH')
        dx,dy=[abs(round(x-y,4)) for x,y in zip(a,b)]
        check(dx==0 or dy==0 or dx==dy,'TRACK_ANGLE')
        segs.append(dict(points=[a,b],net=nets[net],layer=layer,width=width))
    check(0<len(segs)<=5000,'TRACK_COUNT')
    return segs


def counter(rows):
    return Counter((r['layer'],r['net'],r['width'],*sorted((tuple(a),tuple(b))))
                   for r in rows for a,b in zip(r['points'],r['points'][1:]))


def model(name):
    check(name in NAMES,'UNSUPPORTED_BOARD')
    b,=[r for r in read(UI/'examples.json') if r['name']==name]
    asset=read(UI/'nativeProjects.json')[name]
    bindings=read(UI/'fixtures88.json')[name]['bindings']
    for x in (b,asset):
        check(hashlib.sha256(base64.b64decode(x['zip'])).hexdigest()==x['sha256'],'ASSET_HASH')
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(b['zip']))) as z:
        files={p:z.read(p) for p in z.namelist()}
    profile=read(ASSETS/'profiles.json')[name]
    d=dict(profile,layers=b['layers'],pads=b['pads'],labels=b['labels'],vias=b['drills'],traces=b['traces'])
    return b,files,asset,bindings,d


def patch(template,target,d,bindings):
    doc=docs(template)
    docs_original=docs(template)
    pcb=pcb_of(doc)
    available=items(pcb,'LINE')
    proto=available[0][1]
    index=max(int(uid[2:]) for k,uid,q in pcb if re.fullmatch(r'ie\d+',uid or ''))+1
    lines=[]
    for i,v in enumerate(d['traces']):
        uid=available[i][0] if i<len(available) else 'ie'+str(index+i-len(available))
        (x,y),(u,w)=v['points']
        h=d['board']['height']
        def mil(a):
            return round(a/.0254,7)
        lines.append(('LINE',uid,dict(proto,zIndex=int(uid[2:]),netName=v['net'],width=mil(v['width']),
                      layerId=[1,2,16][v['layer']],startX=mil(x),startY=mil(y-h),endX=mil(u),endY=mil(w-h))))
    pos=next(i for i,row in enumerate(pcb) if row[0]=='LINE')
    pcb[:]=[row for row in pcb if row[0]!='LINE']
    pcb[pos:pos]=lines
    for (kind,_),rows in doc.items():
        for _,q in items(rows,'META'):
            if kind in ('BOARD','SCH','SCH_PAGE','PCB'):
                q['title']=target.stem
            if kind=='DEVICE' and q.get('attributes',{}).get('File','').strip()==template.stem:
                q['attributes']['File']=' '+target.stem
        for _,q in items(rows,'ATTR'):
            if q.get('key')=='File' and q.get('value')==template.stem:
                q['value']=target.stem
    encode(template,doc,target)
    built=docs(target)
    g=geometry(built,d,bindings,filled=False)
    if d['layers']>2:
        sheet(built,d,bindings)
    for k in ('COMPONENT','PAD_NET','VIA','POUR','POLY','RULE','RULE_SELECTOR','NET','LAYER','LAYER_PHYS','ATTR'):
        check(items(pcb_of(docs_original),k)==items(pcb_of(built),k),'FIXED_'+k)
    return g


def kicad(work,stem,d):
    def call(*args):
        proc=subprocess.run(['kicad-cli',*args],cwd=work,capture_output=True,timeout=90)
        check(proc.returncode==0,'KICAD_'+args[0].upper()+'_'+args[1].upper()+' '+str(proc.returncode))
    def cmd(kind,action,dest,*opts):
        call(kind,action,*opts,'-o',dest,stem+'.kicad_'+kind)
    command=['--format','json','--exit-code-violations']
    cmd('sch','erc','erc.json',*command)
    cmd('sch','export','nets.xml','netlist','--format','kicadxml')
    prefix='' if d['layers']==2 else '/'
    xml=ET.parse(work/'nets.xml')
    want=expected(d['board'])
    pins=[(node.get('ref')+'.'+node.get('pin'),net.get('name')) for net in xml.findall('./nets/net') for node in net.findall('node')]
    check(len(pins)==len(want) and dict(pins)=={k:prefix+v for k,v in want.items()},'KICAD_NETLIST')
    for phase in ('refill','reopen'):
        extra=['--refill-zones','--save-board'] if phase=='refill' else []
        cmd('pcb','drc',phase+'.json',*command,'--all-track-errors','--schematic-parity',*extra)
        report=read(work/(phase+'.json'))
        check(all(report[k]==[] for k in ['violations','unconnected_items','schematic_parity']) and
              {'warning','error'}<=set(report['included_severities']),'DRC_'+phase)
    r=read(work/'erc.json')
    check(r['sheets'] and not any(x['violations'] for x in r['sheets']),'ERC')
    ls=['F.Cu']+['In%d.Cu'%i for i in range(1,d['layers']-1)]+['B.Cu']
    cmd('pcb','export','cam/','gerbers','--no-protel-ext','--use-drill-file-origin','-l',','.join(ls))
    layers=[]
    for layer in ls:
        key=layer.replace('.','_')
        raw=gerber(work/'cam'/(stem+'-'+key+'.gbr'))
        pads,vias,tracks=parse_cu(raw)
        if layer=='F.Cu':
            check({k:v[0] for k,v in pads.items()}=={k:prefix+v for k,v in want.items()},'CAM_PAD')
        else:
            check(not pads,'INNER_PADS')
        check(Counter(vias)==Counter((prefix+v['net'],tuple(v['at']),('C',.86,.86)) for v in d['vias']),'CAM_VIA')
        idx=LAYERS.get(layer,-1) if not (d['layers']==4 and layer=='In2.Cu') else -1
        check(Counter(tracks)==Counter((prefix+s['net'],s['width'],tuple(sorted(s['points']))) for s in d['traces']
                                        if s['layer']==idx),'CAM_LINES '+layer)
        plane='VCC' if layer=={4:'In2.Cu',6:'In3.Cu'}.get(d['layers']) else 'GND'
        if layer=='In2.Cu' and d['layers']==6:
            check('G36*' not in raw,'CAM_SIGNAL')
            plane=''
        else:
            check(set(re.findall(r'%TO.N,([^*]+)\*%\s*G36\*',raw))=={prefix+plane},'CAM_PLANE')
        layers.append(dict(layer=layer,tracks=len(tracks),plane=plane))
    return layers


def convert(name,board,out):
    check(not out.exists(),'OUTPUT_EXISTS')
    b,files,asset,bindings,d=model(name)
    stem='CP84_'+name
    doc=stem+'.kicad_pcb'
    reference=parse(files[doc])
    root=parse(board)
    check(fixed(root)==fixed(reference),'NON_TRACK_CHANGE')
    traces=extract(root,d)
    base=counter(d['traces'])
    check(counter(extract(reference,d))==base,'REFERENCE_DRIFT')
    current=counter(traces)
    check(all(k==1 or k<=base[x] for x,k in current.items()),'DUPLICATED_TRACK')
    d['traces']=traces
    version=subprocess.run(['kicad-cli','version'],check=True,capture_output=True,text=True,timeout=20).stdout.strip()
    check(version.startswith('10.'),'KICAD_10_REQUIRED')
    with TemporaryDirectory() as tmp:
        w=Path(tmp)
        files[doc]=board
        for n,v in files.items():
            p=w/n
            check(p.resolve().is_relative_to(w),'PATH')
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(v)
        stack=kicad(w,stem,d)
        saved=(w/doc).read_bytes()
        again=parse(saved)
        check(counter(extract(again,d))==current,'SAVED_TRACK_CHANGE')
        check(fixed(again)==fixed(reference),'SAVED_OTHER_CHANGE')
        files[doc]=saved
        template=w/asset['file']
        template.write_bytes(base64.b64decode(asset['zip']))
        key=hashlib.sha256(repr(sorted(current.items())).encode()).hexdigest()[:10]
        prefix='CP89_'+name+'_'+key
        batch=w/'out'
        batch.mkdir()
        target=batch/(prefix+'.epro2')
        g=patch(template,target,d,bindings)
        zfile=batch/(prefix+'.zip')
        with zipfile.ZipFile(zfile,'x') as z:
            for f,v in files.items():
                z.writestr(zipfile.ZipInfo(f,(2026,12,18,0,0,0)),v,compress_type=8)
        report=dict(case=name,tool=version,status='OFFLINE_MATCH_PENDING_WEB',release=False,
                    nativeDRC='NOT_RUN',erc=0,drc=[0,0],unconnected=0,parity=0,
                    inputSHA=hashlib.sha256(board).hexdigest(),baselineSHA=b['sha256'],
                    nativeTemplateSHA=asset['sha256'],kicadSHA=sha(zfile),nativeSHA=sha(target),
                    geometry=g,stack=stack,removed=sorted((base-current).elements()),
                    added=sorted((current-base).elements()),templateChannels=len(bindings))
        (batch/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
        for item in ('refill.json','reopen.json','erc.json'):
            shutil.copyfile(w/item,batch/item)
        # Publish only after DRC, copper comparison and native readback have all succeeded.
        out.mkdir(parents=True,exist_ok=False)
        for p in batch.iterdir():
            with (out/p.name).open('xb') as f:
                f.write(p.read_bytes())
        return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Transfer track edits to a new review copy, never overwrite a project.')
    parser.add_argument('case',choices=NAMES)
    parser.add_argument('pcb',type=Path)
    parser.add_argument('output',type=Path)
    a=parser.parse_args()
    try:
        check(a.pcb.stat().st_size<=4_000_000,'BOARD_SIZE')
        print(json.dumps(convert(a.case,a.pcb.read_bytes(),a.output),indent=2))
    except Exception as err:
        print(json.dumps(dict(status='BLOCKED',issue=str(err)[:180],release=False)),file=sys.stderr)
        sys.exit(2)
