"""Mixed signal exercises for 3.3 V, unloaded outputs. No board-level lookup."""
import base64,hashlib,io,json,re,zipfile
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import evidence34,header40
import catalog37
import bank28 as b
from bank28 import c,check,items,quality
from providers import strict

LED=c.HERE/'templates/CP73_LED_NATIVE.epro2'
LED_SHA='76e8d50720b002ae205aac7aebad796cded8acdd60b3bfd2d77e9e9ec5d53cef'
PARTS={**catalog37.EXTRA,'Y':('10k','RC0603FR-0710KL','C98220'),'U':('10k','0603WAF1002T5E','C25804'),
       'C':('10n','0603B103K250NT','C285099'),'L':('270','0603WAF2700T5E','C22966'),
       'D':('RED','KT-0603R','C2286')}
MODE={'F':'低通一级','T':'低通两级','V':'二分压','L':'红灯指示'}
DETAIL={'F':'LP1 / 1591.549 Hz','T':'LP2 / 595.620 Hz','V':'DIV / VIN x 0.5','L':'RED / ANODE TAP'}
FAMILY={'Y':'国巨','U':'厚声','H':'风华高科','F':'富捷'}


def validate(spec):
    check(type(spec)==dict and {'lanes','family'}<=set(spec)<={'lanes','family','cap','limit','header'},'SPEC')
    if 'header' in spec:check(spec['header']==header40.CODE,'HEADER')
    check(type(spec['lanes'])==str and re.fullmatch('[FTVL]{2,4}',spec['lanes']),'LANES')
    check(type(spec['family'])==str and spec['family'] in FAMILY and set(spec['lanes'])!={'L'},'FAMILY')
    if 'cap' in spec:check(spec['cap']=='C327204' and set(spec['lanes']) & set('FT'),'CAP')
    if 'limit' in spec:check(spec['limit'] in catalog37.origin.LIMIT and 'L' in spec['lanes'],'LIMIT')
    return spec


def title(spec):
    validate(spec)
    if 'header' in spec or 'cap' in spec or 'limit' in spec or catalog37.origin.expanded(spec):
        suffix=(('K' if 'cap' in spec else '')+catalog37.origin.LIMIT.get(spec.get('limit'),'')) or 'N'
        return ('CP42_' if 'header' in spec else 'CP39_')+spec['lanes']+'_'+spec['family']+'_'+suffix
    return 'CP33_'+spec['lanes']+'_'+spec['family']


def contract(spec):
    nets,parts={},{}
    for i,mode in enumerate(validate(spec)['lanes'],1):
        a,m,u='IN'+str(i),'MID'+str(i),('TAP' if mode=='L' else 'OUT')+str(i)
        nets['J'+str(2*i-1)]=(a,'GND')
        nets['J'+str(2*i)]=(u,'GND')
        for j in range(1,3 if mode=='T' else 2):
            end=m if mode=='T' and j==1 else u
            r=f'R{i}{j}'
            nets[r]=(a,end)
            parts[r]='L' if mode=='L' else spec['family']
            if mode=='L':ref,pair,part=f'D{i}1',('GND',end),'D'
            elif mode=='V':ref,pair,part=f'R{i}3',(end,'GND'),spec['family']
            else:ref,pair,part=f'C{i}{j}',(end,'GND'),'C'
            nets[ref]=pair
            parts[ref]=part
            a=end
    if 'cap' in spec or 'limit' in spec:
        parts={k:('K' if v=='C' and 'cap' in spec else catalog37.origin.LIMIT[spec['limit']] if v=='L' and 'limit' in spec else v)
               for k,v in parts.items()}
    return {ref+'.'+str(j):n for ref,v in nets.items() for j,n in enumerate(v,1)},parts


def vertical(sym,led):
    # K is pin 1 at the bottom of a vertical LED. R pin 1 is at the top.
    def rotate(a,x='x',y='y'):
        u,v=a[x],a[y]
        a[x],a[y]=(v,-u) if led else (-v,u)
    for _,p in items(sym,'PIN'):
        rotate(p)
        p['rotation']=(p['rotation']+(90 if led else 270))%360
    for _,p in items(sym,'POLY'):
        for q in p['points']:rotate(q)
    for _,p in items(sym,'RECT'):
        for i in ('1','2'):rotate(p,'dotX'+i,'dotY'+i)
        for k in ('dotX','dotY'):p[k+'1'],p[k+'2']=sorted([p[k+'1'],p[k+'2']])


def compose(spec):
    pins,parts=contract(spec)
    lanes=spec['lanes']
    d=b.compose([[2 if m=='T' else 1,10] for m in lanes],title(spec))
    sch,pcb=c.page(d),c.bridge.pcb_of(d)
    original=c.attrs(pcb)
    by_ref={c.children(sch,i).get('Designator'):i for i,_ in items(sch,'COMPONENT')}
    board_ref={c.children(pcb,i)['Designator']:i for i,_ in items(pcb,'COMPONENT')}
    dev=lambda a,uid:items(a['DEVICE',uid],'META')[0][1]
    r=dev(d,original['R11'][1]['Device'])['attributes']
    if 'L' in lanes:
        check(c.bridge.sha(LED)==LED_SHA,'LED_SOURCE')
        lib=c.docs(LED)
        lf=dev(lib,c.attrs(c.bridge.pcb_of(lib))['D1'][1]['Device'])['attributes']
        # Old templates used the same local footprint UUID for unrelated parts.
        lid=b.digest('S33-LED-0603')
        d['FOOTPRINT',lid]=deepcopy(lib['FOOTPRINT',lf['Footprint']])
    for group in b.rc_sheet.frame(d)[:2]:
        group['Title']['value']='Mixed I/O / 3V3'
        group['Rev']['value']='S33'
    b.rc_sheet.frame(d)[2].update(Title=' Mixed I/O / 3V3',Rev=' S33')
    for _,text in items(sch,'TEXT'):
        v=text['value']
        if v.startswith('CH'):
            idx=int(v[2])
            text.update(value=f'CH{idx}  /  '+DETAIL[lanes[idx-1]])
        elif v.startswith('COSTPILOT'):text['value']='COSTPILOT  /  MIXED I/O  /  S33'
        else:text.update(x=530,value='3V3  /  COMMON GND  /  HIGH Z ONLY  /  TAP = LED ANODE')
    for ref,part in parts.items():
        shunt=ref[0]=='D' or ref.endswith('3')
        src='C'+ref[1]+'1' if shunt else ref
        comp,old=original[src]
        ss,pp=by_ref[src],board_ref[src]
        meta=dev(d,old['Device'])
        props=meta['attributes']
        sid=props['Symbol']
        led=part=='D'
        if shunt:
            proto=lf if led else r
            props.update({'Origin Footprint':proto['Origin Footprint'],'Footprint':lid if led else proto['Footprint']})
            symbol=deepcopy((lib if led else d)['SYMBOL',proto['Symbol']])
            vertical(symbol,led)
            d['SYMBOL',sid]=symbol
            # Preserve tap centre and land both track endpoints on actual pad centres.
            y=comp['y']+b.mil(.775)
            half=.7875 if led else .825
            comp.update(y=round(y-b.mil(half),7),angle=90 if led else 270)
            count=0
            for _,track in items(pcb,'LINE'):
                if (track['netName']=='GND' and track['startX']==comp['x'] and
                        abs(track['startY']-(y-b.mil(1.55)))<.0001):
                    track['startY']=round(y-b.mil(2*half),7)
                    count+=1
            check(count==1,'SHUNT_TRACK')
            for key,pad in items(pcb,'PAD_NET'):
                _,owner,num,pad_id=json.loads(key)
                if owner==pp:
                    check((pad_id,num) in [(pid,p['num']) for pid,p in items(d['FOOTPRINT',props['Footprint']],'PAD')],'PAD')
                    pad['padNet']=pins[ref+'.'+num]
        symbol=d['SYMBOL',sid]
        value,model,code=PARTS[part]
        name='CP33_'+ref+'_'+code
        # Keep instance identity stable during edits, version the changed library definitions.
        did,new_sid=b.digest('device/'+name),b.digest('symbol/'+name)
        d['DEVICE',did]=d.pop(('DEVICE',old['Device']))
        d['SYMBOL',new_sid]=d.pop(('SYMBOL',sid))
        props['Symbol']=new_sid
        meta['title']=items(symbol,'META')[0][1]['title']=name
        props.update(Nominal=value,Value=model,Supplier=code,Name=name,Designator=ref[0]+'?')
        for _,a in items(symbol,'ATTR'):
            if a['key'] in ('Value','Name','Designator'):a['value']=props[a['key']]
        fields=dict(props,Device=did,Designator=ref)
        for group,parent in [(sch,ss),(pcb,pp)]:
            for _,a in items(group,'ATTR'):
                if a['parentId']!=parent or a['key'] not in fields:continue
                if group is sch and a['key']=='Footprint':continue
                a['value']=fields[a['key']]
                if led and group is sch and a['key'] in ('Nominal','Designator'):a['x']+=12
    rename={'OUT'+str(i):'TAP'+str(i) for i,m in enumerate(lanes,1) if m=='L'}
    for _,a in items(sch,'ATTR'):
        if a['key']=='NET':a['value']=rename.get(a['value'],a['value'])
    for i,(t,key,v) in enumerate(pcb):
        if t=='NET':
            name=json.loads(key)[1]
            if name in rename:pcb[i]=(t,json.dumps(['NET',rename[name]],separators=(',',':')),v)
        if t in ('LINE','PAD_NET'):
            field='padNet' if t=='PAD_NET' else 'netName'
            v[field]=rename.get(v[field],v[field])
    if 'header' in spec:header40.install(d,pins)
    return {k:d[k] for kind in dict.fromkeys(k[0] for k in d) for k in d if k[0]==kind}


def generate(spec):
    import studio
    pins,parts=contract(spec)
    with TemporaryDirectory() as td:
        file=Path(td)/(title(spec)+'.epro2')
        b.encode(compose(spec),file)
        counts=c.audit(file,pins)
        doc=c.docs(file)
        for pcb in (True,False):b.connectivity(doc,None,pcb,expected=pins)
        b.check_labels(doc)
        frame=dict(b.native_frame(doc),revision='S42' if 'header' in spec else 'S33',caption='MIXED I/O')
        issues=[]
        layout=quality.board_checks(doc,issues)
        check(not issues,'LAYOUT '+str(issues[:2]))
        g=studio.geometry(file)
        g['silks']=b.native25.silk_positions(doc)
        rows=[]
        sch=c.page(doc)
        byref={v['Designator']:v for uid,_ in items(sch,'COMPONENT') if (v:=c.children(sch,uid)).get('Designator')}
        for ref,(comp,a) in c.attrs(c.bridge.pcb_of(doc)).items():
            f=items(doc['DEVICE',a['Device']],'META')[0][1]['attributes']
            triple=(f['Nominal'],f['Value'],f['Supplier'])
            check(triple==(byref[ref]['Nominal'],byref[ref]['Value'],byref[ref]['Supplier']),'SCH_BOM')
            check((a['Nominal'],a['Supplier'],a['Footprint'])==(triple[0],triple[2],f['Footprint']),'PCB_BOM')
            if ref in parts:check(triple==PARTS[parts[ref]],'PART')
            rows.append(dict(ref=ref,model=f['Value'],supplier=f['Supplier'],value=f['Nominal']))
        import connector35
        raw=file.read_bytes()
        project=dict(file=file.name,native=evidence34.native(raw,file.name),spec=spec,archive=base64.b64encode(raw).decode(),sha256=hashlib.sha256(raw).hexdigest(),
                    counts=counts,rows=rows,connectors=(header40 if 'header' in spec else connector35).inspect(doc,rows,c.pin_map(c.bridge.pcb_of(doc))),geometry=g,diagram=dict(b.sheet18.view(doc),frame=frame),
                    layout=layout,height=len(spec['lanes'])*10+2)
        project['quoteTemplate']=connector35.template(project)
        import supply38
        project['library37']=catalog37.rows(project)
        project['origin']=catalog37.origin.census(rows)
        project['selectionParts']=catalog37.rows(project,True)
        project['supplyTemplates']=supply38.template(project)
        return project


def recover(archive):
    data=base64.b64decode(archive,validate=True)
    check(len(data)<=800000,'SIZE')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        check(len(z.infolist())==2 and all(i.file_size<=3000000 and i.compress_type in (0,8) for i in z.infolist()),'ZIP')
        name=strict(z.read('project2.json'))['title']
        check(re.fullmatch('CP33_[FTVL]{2,4}_[YU]|CP(?:39|42)_[FTVL]{2,4}_[YUHF]_(?:N|K|P|KP|G|KG)',name),'TITLE')
        _,lanes,family,*rest=name.split('_')
        spec=dict(lanes=lanes,family=family)
        if name.startswith('CP42_'):spec['header']=header40.CODE
        if rest and 'K' in rest[0]:spec['cap']='C327204'
        if rest and 'P' in rest[0]:spec['limit']='C137754'
        if rest and 'G' in rest[0]:spec['limit']='C286581'
        check(title(spec)==name,'TITLE')
        obj=generate(spec)
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(obj['archive']))) as ref:
            check(sorted(z.namelist())==sorted(ref.namelist()) and all(z.read(k)==ref.read(k) for k in ref.namelist()),'DRIFT')
    obj.update(native=evidence34.native(data,obj['file']),archive=archive,sha256=hashlib.sha256(data).hexdigest())
    return obj
