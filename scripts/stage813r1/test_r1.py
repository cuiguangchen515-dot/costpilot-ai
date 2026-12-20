"""Offline only. Generated temporary files are test doubles, never web evidence."""
import csv
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
import channel as g

def save(p,d):
    p.write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8')

def simulate(path,target,ch=None,damage=None):
    with zipfile.ZipFile(path) as z,zipfile.ZipFile(target,'w',8) as out:
        for n in z.namelist():
            b=z.read(n)
            if n=='project2.json':
                b=json.dumps(dict(json.loads(b),title=g.NAME)).encode()
            if n.endswith('.epru') and ch:
                d=g.docs(path)
                table=g.attrs(g.pcb_of(d))
                channels={a['attrs'][g.KEY]:ch[r] for r,(a,_) in table.items()}
                lines=[];board=False;broken=False
                for line in b.decode().splitlines():
                    h,v=g.split_record(line)
                    kind=json.loads(h)['type']
                    if kind=='DOCHEAD':board=json.loads(v)['docType']=='PCB'
                    if board and kind=='COMPONENT':
                        c=json.loads(v)
                        c['attrs'][g.CHANNEL]=channels[c['attrs'][g.KEY]]
                        line=h+'||'+json.dumps(c)+'|'
                    if board and kind==damage and not broken:
                        c=json.loads(v);c['testDrift']=True;broken=True
                        line=h+'||'+json.dumps(c)+'|'
                    lines.append(line)
                if damage:assert broken
                b=('\n'.join(lines)+'\n').encode()
            out.writestr(n,b)

def write_csv(f,rows):
    with f.open('w',encoding='utf-16',newline='') as stream:
        t=csv.writer(stream,delimiter='\t')
        t.writerow(['变更','动作','对象','导入前','导入后'])
        t.writerows(rows)

def tests(base,control,old):
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)/'evidence';folder.mkdir()
        def step(phase,expect,reason=''):
            r=g.evaluate(base,folder,phase)
            print(phase,r['decision'],r['issues'])
            assert r['decision']==expect and reason in str(r['issues']),r
        step('source','BLOCKED','MISSING')
        before=folder/'before.epro2'
        simulate(control/'before.epro2',before)
        s=g.read(control/'schematic.enet')
        sch=folder/'schematic.enet';pcb=folder/'pcb.enet'
        save(sch,s)
        b=g.read(old/'BOTH/schematic.enet')
        save(pcb,b)
        step('source','BLOCKED','MIXED_PROJECT')
        save(sch,b)
        step('source','BLOCKED','NEED_SCHEMATIC_ENET')
        save(sch,s)
        b['projectId']=s['projectId']
        for uid,comp in b['components'].items():
            for k in ('Device','Footprint'):comp['props'][k]=s['components'][uid]['props'][k]
        save(pcb,b)
        step('source','BLOCKED','HISTORICAL_PROJECT')
        s['projectId']=b['projectId']='unit-test-only'
        save(sch,s);save(pcb,b)
        step('source','SOURCE_MATCH_PREVIEW_ONLY')
        channels={k:v[g.CHANNEL] for k,v in g.parts(sch).items()}
        uid=next(iter(s['components']))
        field=s['components'][uid]['props']
        orig=field[g.CHANNEL];field[g.CHANNEL]=next(v for v in channels.values() if v!=orig)
        save(sch,s);step('source','BLOCKED','COLLISION')
        field[g.CHANNEL]=orig;save(sch,s)
        e=next(iter(b['components'][uid]['pinInfoMap'].values()))
        net=e['net'];e['net']='TEST';save(pcb,b)
        step('source','BLOCKED','NET_DIFF')
        e['net']=net;save(pcb,b)
        path=folder/'changes.csv'
        rows=[['✓','修改属性',r+':通道ID','',v,''] for r,v in channels.items()]
        rule=['','新增设计规则','物理导线：copperThickness2oz','-','copperThickness2oz','']
        for bad in [rows[:4],rows+[rows[1]],rows+[['✓',*rule[1:]]],
                    rows+[['✓','修改网络','C1:1','GND','VOUT']],rows+[['','修改属性','J1:名称','x','y']],
                    rows[:-1]+[[*rows[-1][:4],rows[0][4]]]]:
            write_csv(path,bad)
            step('preview','BLOCKED')
        write_csv(path,rows+[rule]);step('preview',g.READY)
        synced=folder/'synced.epro2'
        for kind in ('RULE','LINE','VIA','PAD_NET','ATTR','POLY'):
            simulate(before,synced,channels,kind)
            step('applied','BLOCKED','DRIFT')
        swapped=dict(channels);swapped['C1'],swapped['C2']=channels['C2'],channels['C1']
        simulate(before,synced,swapped)
        step('applied','BLOCKED','CHANNEL')
        simulate(before,synced,channels)
        step('applied','SYNC_MATCH_5_OF_5')
        simulate(control/'after.epro2',folder/'after.epro2',channels)
        shutil.copyfile(sch,folder/'reopen.enet')
        (folder/'01_review.txt').write_text('SIMULATION ONLY')
        shutil.copyfile(old/'BOTH/bom.xlsx',folder/'bom.xlsx')
        step('check','BLOCKED','BOM_FLAGS')
        shutil.copyfile(control/'bom.xlsx',folder/'bom.xlsx')
        step('check',g.PENDING)
        shutil.copyfile(synced,before)
        for c in b['components'].values():c['props'][g.CHANNEL]=channels[c['props']['Designator']]
        save(pcb,b)
        step('source','DIRECT_MATCH_NO_SYNC')
        step('preview','BLOCKED','SKIP_SYNC')
        synced.unlink();path.unlink()
        step('check',g.PENDING)
        print('OFFLINE TESTS ONLY, native R1 NOT_RUN, release=false')

if __name__=='__main__':tests(*map(Path,sys.argv[1:]))
