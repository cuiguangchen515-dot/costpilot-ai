"""Replay fixed UI commands from a verified base. Never trust incoming paths or execute input."""
from pathlib import Path
import argparse
import base64
from collections import Counter
from copy import deepcopy
import hashlib
import io
import json
import re
import sys
from unittest.mock import patch

from review import contents,check,ROOT,strict,Studio
import engineering as e

CASES = {'RC':(1,['把 R1 改为 68 kΩ','把 C1 改为 10 nF',None,None]),
         'LED':(2,['R1 换成 RC0603FR-0710KP',None])}


def compare(path,project):
    check(not path.is_symlink() and path.is_file() and path.stat().st_size<2000000,'PROJECT')
    raw=path.read_bytes()
    check(contents(path)==contents(io.BytesIO(base64.b64decode(project.pop('archive')))),'ARCHIVE')
    project['sha256']=hashlib.sha256(raw).hexdigest()
    project['quality']['sha256']=project['sha256']
    return raw


def canonical(value):
    # Browser JSON writes integer-valued floats without the decimal part. Preserve boolean types.
    def number(v):
        x=float(v)
        return int(x) if x.is_integer() else x
    return json.dumps(json.loads(json.dumps(value),parse_float=number),sort_keys=True)


def replay(folder,family):
    idx,steps=CASES[family]
    demand=strict((ROOT/'brain/demands.json').read_bytes())[idx]
    s=Studio()
    turn=s.respond(dict(op='ask',session='',revision=0,provider='mock',confirmed=False,text=demand['text']))
    session=turn.pop('session')
    def send(op,**kw):
        return s.respond(dict(op=op,revision=1,session=session,**kw))
    seen={}
    stack=[]
    for n,cmd in enumerate(['base']+steps):
        tag=family+str(n)
        path=folder/(tag+'.json')
        check(not path.is_symlink() and path.is_file() and path.stat().st_size<300000,'RECORD')
        data=strict(path.read_bytes())
        info=data['edit']
        file=info['file']
        archive=folder/(tag+'.epro2')
        if n==0:
            check(re.fullmatch('CPAI1_'+family+r'_[a-f0-9]{10}\.epro2',file),'BASE_NAME')
            with patch('core_tools.secrets.token_hex',return_value=Path(file).stem.split('_')[-1]):
                project=send('generate')
            project.pop('geometry')
            raw=compare(archive,project)
            editor=e.Snapshot(file,raw)
            check(editor.digest==project['sha256'],'BASE_DIGEST')
            check(editor.digest==info['sha256'],'BASE_FILE')
            # Re-encode on this platform, while keeping the recorded source hash in the plan.
            expected=send('inspect')
            expected.pop('archive')
            expected['sha256']=editor.digest
            expected['quality']['sha256']=editor.digest
            stack.append((file,raw))
        elif cmd:
            check(re.fullmatch('CP95_'+family+r'_[a-f0-9]{12}\.epro2',file) and file not in seen,'EDIT_NAME')
            with patch('editor.secrets.token_hex',return_value=Path(file).stem.split('_')[-1]):
                plan=send('preview',version=n-1,text=cmd)
            check(plan['status']=='PREVIEW','PREVIEW')
            expected=send('apply',version=n-1,ticket=plan['ticket'])
            raw=compare(archive,expected)
            stack.append((file,raw))
        else:
            expected=send('undo',version=n-1)
            raw=compare(archive,expected)
            stack.pop()
            check(stack[-1]==(file,raw),'UNDO_NOT_IDENTICAL')
        expected=deepcopy(expected)
        for i,step in enumerate(expected['history']):
            step['source']=hashlib.sha256(stack[i][1]).hexdigest()
            step['target']=hashlib.sha256(stack[i+1][1]).hexdigest()
        check(file==expected['file'],'FILE')
        seen[file]=raw
        # Reproduce the entire public record except variable timing.
        row=dict(version='S9.9-RC1',edit=expected,app='CostPilot-AI',release=False,mode='mock',
                 turns=[turn],project=project,nativeDRC='NOT_RUN')
        if n==0 and family=='RC':
            row['quote']=send('demo',count=3)
        elif family=='RC':
            row['quote']=send('reprice',count=3,demo=True,version=n,sha256=s.sessions[session]['editor'].stack[-1].digest)
            row['quote']['editQuote'].update(baseSha256=hashlib.sha256(stack[0][1]).hexdigest(),
                                            sha256=expected['sha256'])
        for entry in (data,row):
            for attempt in entry['turns'][0]['attempts']:
                attempt.pop('ms',None)
        check(canonical(row)==canonical(data),'REPLAY_'+tag)
        print(tag,'MATCH',file)
    image=folder/(family+'.png')
    check(not image.is_symlink() and image.is_file() and 500<image.stat().st_size<8000000
          and image.read_bytes()[:8]==bytes.fromhex('89504e470d0a1a0a'),'SCREENSHOT')
    final=family+str(len(steps)//2)
    return strict((folder/(final+'.json')).read_bytes())['edit']['file'],folder/(final+'.epro2')


def _active_layer_delta(src, doc, old, new):
    """Explain a single PCB layer-selection difference. Never change either document."""
    boards = [key for key in src if key[0] == 'PCB']
    if len(boards) != 1 or src.keys() != doc.keys():
        return None
    key = boards[0]
    def layer(rows):
        selected = [(i, v) for t, i, v in rows if t == 'ACTIVE_LAYER']
        if len(selected) != 1 or selected[0][0] != 'ACTIVE_LAYER':
            return None
        body = selected[0][1]
        if type(body) is not dict or set(body) != {'layerId'}:
            return None
        n = body['layerId']
        if type(n) is not int or n not in (1, 2):
            return None
        kind = {1:'TOP', 2:'BOTTOM'}[n]
        expected = '["LAYER",%d]' % n
        matches = [v for t, i, v in rows if t == 'LAYER' and i == expected]
        if len(matches) != 1 or matches[0].get('layerType') != kind:
            return None
        return n
    a, b = layer(src[key]), layer(doc[key])
    if not a or not b or a == b:
        return None
    def selection(n):
        return Counter([(*key, 'ACTIVE_LAYER', 'ACTIVE_LAYER', json.dumps({'layerId':n}))])
    if old - new == selection(a) and new - old == selection(b):
        return a, b
    return None


def native(project,folder,*,diagnose_view=False):
    # Strict by default. Diagnostics still require an exact import and all native checks.
    selection = None
    src=e.core.docs(project)
    pcb=e.core.bridge.pcb_of(src)
    def norm(d):
        return Counter((k,u,t,i,json.dumps(v,sort_keys=True)) for (k,u),rows in d.items()
                       for t,i,v in rows if t!='POURED')
    for name in ['before','after']:
        doc=e.core.docs(folder/(name+'.epro2'))
        old, new = norm(src), norm(doc)
        if doc.keys()!=src.keys() or old!=new:
            if diagnose_view and name=='after':
                selection = _active_layer_delta(src,doc,old,new)
            check(selection is not None,'DESIGN_DRIFT_'+name)
        board=e.core.bridge.pcb_of(doc)
        fills=e.items(board,'POURED')
        if name=='before':
            check(not fills,'UNEXPECTED_CACHE')
        else:
            pours=e.items(board,'POUR')
            layers={(v['netName'],v['layerId']) for _,v in e.items(pcb,'POUR')}
            check(len(pours)==len(fills)==len(layers) and {('GND',1),('GND',2)}<=layers
                  and {(v['netName'],v['layerId']) for _,v in pours}==layers,'POUR_LAYERS')
            check({tuple(json.loads(uid)) for uid,v in fills if any(x['fill'] and x['path'] for x in v['pourFill'])}
                  =={('POURED',uid) for uid,_ in pours},'FILL_PATHS')
    pins=e.core.pin_map(pcb)
    refs=e.core.attrs(pcb)
    ids=[]
    for name in ['schematic','pcb']:
        net=strict((folder/(name+'.enet')).read_bytes())
        ids.append(net['projectId'])
        got={}
        seen=set()
        for item in net['components'].values():
            p=item['props']
            ref=p['Designator']
            check(ref in refs and ref not in seen,'REF')
            seen.add(ref)
            comp,a=refs[ref]
            for key in ('Channel ID','Unique ID'):
                check(p[key]==comp['attrs'][key],key+' '+ref)
            for key in ('Device','Footprint','Nominal','Supplier'):
                check(p[key]==a[key],key+' '+ref)
            device=e.one(v for _,v in e.items(src['DEVICE',a['Device']],'META'))['attributes']
            check(p['Value']==device['Value'],'MODEL '+ref)
            for pin in item['pinInfoMap'].values():
                key=ref+'.'+pin['number']
                check(key not in got,'DUPLICATE_PIN')
                got[key]=pin['net']
        check(got==pins and seen==set(refs),'NETLIST')
    check(ids[0] and ids[0]==ids[1],'PROJECT')
    for name in ['drc1.pdf','drc2.pdf']:
        path=folder/name
        with path.open('rb') as f:
            check(path.stat().st_size>1024 and f.read(5)==b'%PDF-','DRC_EVIDENCE')
    if selection:
        print('VIEW_LAYER_CHANGED_ONLY_PENDING_MANUAL_DRC',
              'ACTIVE_LAYER %d -> %d' % selection, len(refs), 'components', len(pins),
              'pads strict=DESIGN_DRIFT_after release=false')
    else:
        print('NATIVE_RECORDS_MATCH_PENDING_MANUAL_DRC',len(refs),'components',len(pins),'pads release=false')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--prepare',type=Path)
    p.add_argument('--native',choices=CASES)
    args=p.parse_args()
    try:
        targets={k:replay(args.folder,k) for k in CASES}
        print('EDIT_DOWNLOADS_MATCH 8 snapshots release=false')
        if args.prepare:
            args.prepare.mkdir(exist_ok=False)
            for file,src in targets.values():
                (args.prepare/file).write_bytes(src.read_bytes())
                print('ISOLATED_IMPORT',file)
        if args.native:
            native(targets[args.native][1],args.folder.parent/'eda'/args.native)
    except Exception as exc:
        print('BLOCKED',type(exc).__name__,str(exc)[:140],'release=false')
        sys.exit(2)
