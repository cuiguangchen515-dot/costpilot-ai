"""Read-only validation of the four S89 native revisions. DRC always needs separate review."""
import hashlib
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path
from shutil import copyfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage87r2'))
from review import records, audit_links
from current import (read, check, title, docs, geometry, parts, sha, sheet, unique,
                     fingerprint, expected, net_profile, check_symbols, pcb_of, delta, compare, bom, xlsx)

NAMES=('BUS4','BUS6','NODE4','NODE6')
FILES=('before.epro2','after.epro2','schematic.enet','bom.xlsx')
OPTIONAL=('drc1.png','drc2.png','drc1.pdf','drc2.pdf','drc.pdf','warning.txt')
PASS='FILES_MATCH_PENDING_DRC_REVIEW'
# Restricted to the exact 29 V4.1.128 display defaults observed in the NODE4 pair.
DISPLAY_DEFAULTS=dict.fromkeys(('ALL COMPONENT PROPERTY TESTPOINT SUTUREHOLE TEXT IMAGE DIMENSION '
                                'FPC_STIFFENER BOARDOUTLINE SLOTREGION COPPERFILLED LINE SHELL '
                                'BOSS CREASE TOPSHELLCUT SIDESHELLCUT TOPBOTTOMENTITY SIDEENTITY D3BODY').split())
DISPLAY_DEFAULTS.update(TRACK=0,PAD=0,VIA=0,PICTURE=.5,COPPEROUTLINE=.3,FILLREGIEN=.3,
                        PROHIBITEDREGION=0,CONSTRAINT=.5)



def require(p):
    check(p.is_file() and not p.is_symlink(), 'MISSING_OR_LINK '+p.name)
    check(0<p.stat().st_size<=32_000_000, 'SIZE '+p.name)


def native_file(p):
    require(p)
    with zipfile.ZipFile(p) as z:
        keys=z.namelist()
        check(not any(k.endswith(('FlyingProbeTesting.json','.GTL','.GBL')) for k in keys),
              'GERBER_INSTEAD_OF_PROJECT')
        check(len(keys)==len(set(keys)) and 'project2.json' in keys and
              sum(k.endswith('.epru') for k in keys)==1,'NOT_NATIVE_PROJECT')
        check(sum(e.file_size for e in z.infolist())<=64_000_000 and z.testzip() is None,'PROJECT_ZIP')


def normalized(path):
    ids,rows=records(path)
    result=Counter()
    display=0
    fills=0
    for (tag,k,i,present,v),qty in rows.items():
        if tag[0]=='PCB' and k=='POURED':
            fills+=qty
            continue
        if tag[0]=='PCB' and k=='PRIMITIVE' and present:
            q=json.loads(v)
            kind=json.loads(i)
            default=DISPLAY_DEFAULTS.get(kind[1], 'unknown') if len(kind)==2 and kind[0]=='PRIMITIVE' else 'unknown'
            if isinstance(q,dict) and set(q)=={'display','pick','transparency','viewMode'} and \
                    default!='unknown' and type(q['transparency']) is type(default) and \
                    q['transparency']==default and q['viewMode'] is None:
                v=json.dumps(dict(display=q['display'],pick=q['pick']),sort_keys=True)
                display+=qty
        result[tag,k,i,present,v]+=qty
    return ids,result,display,fills


def baseline(root,n):
    check(n in NAMES,'UNKNOWN_CASE')
    cfg=read(root/'registry.json')
    row=cfg['cases'][n]
    plan=root/'proof'/n/'routes.json'
    src=root/'projects'/row['file']
    check(sha(plan)==row['plan'] and sha(src)==row['sha'],'CHANGED_INPUT')
    native_file(src)
    check(title(src)==src.stem,'INPUT_TITLE')
    d=read(plan)
    doc=docs(src)
    stats=geometry(doc,d,row['bindings'],filled=False)
    check(stats==row['geometry'] and stats['layers']==int(n[-1]),'INPUT_GEOMETRY')
    sheet(doc,d,row['bindings'])
    audit_links(doc)
    return cfg,row,d,src


def snapshot(p,src,d,row,after):
    native_file(p)
    check(sha(p)!=row['sha'],'INPUT_AS_EXPORT')
    check(title(p)==src.stem,'WRONG_PROJECT_TITLE')
    doc=docs(p)
    info=geometry(doc,d,row['bindings'],filled=after)
    sch=sheet(doc,d,row['bindings'])
    links=audit_links(doc)
    ids,a,_,_=normalized(src)
    ids2,b,disp,fills=normalized(p)
    check(ids==ids2,'DOCUMENT_SET')
    if a!=b:
        types=sorted({t[0][0]+'.'+t[1] for t in (a-b)+(b-a)})
        raise ValueError('RECORD_DRIFT '+','.join(types[:8]))
    check(fills==info['fills'],'FILL_COUNT')
    return dict(title=title(p),geometry=info,sheet=sch,links=links,preserved=sum(a.values()),
                displayDefaults=disp,sha256=sha(p))


def validate_net(p,row,d,old,out):
    require(p)
    profile=net_profile(p)
    out['sourceProfile']=profile['profile']
    check(profile['profile']=='SCH_FIELDS_PRESENT','NEED_SCH_PAGE '+profile['profile'])
    pid=fingerprint(p)
    out['projectHash']=pid
    check(pid not in old,'OLD_PROJECT_ID')
    a=parts(p)
    refs=row['bindings']
    check(set(a)==set(refs),'REFS')
    for r,v in a.items():
        for k,w in refs[r].items():
            check(v.get(k)==w,'BINDING '+r+' '+k)
        check(v.get('Convert to PCB')==v.get('Add into BOM')=='yes','FLAGS '+r)
    raw=read(p)
    records=raw['components']
    check(all(k and k==v['props']['Unique ID'] for k,v in records.items()),'UID')
    check(all(k==str(q['number']) for v in records.values() for k,q in v['pinInfoMap'].items()),'PIN_NUMBER')
    pins=unique((v['props']['Designator']+'.'+k,q['net']) for v in records.values() for k,q in v['pinInfoMap'].items())
    check(pins==expected(d['board']) and set(raw['designRule']['netRule'])==set(pins.values()),'SCH_NET')
    return dict(components=len(a),pins=len(pins),nets=len(set(pins.values())),sha256=sha(p))


def validate_bom(p,row,d,out):
    require(p)
    values=xlsx(p)
    check(values,'BOM_EMPTY')
    out['blankFlags']={k:sum(not r.get(k) for r in values) for k in ('Add into BOM','Convert to PCB')}
    return bom(p,d['board'],row['bindings'])


def evaluate(root,ret,n,early=False):
    cfg,row,d,src=baseline(root,n)
    folder=ret/n
    check(not folder.is_symlink() and not ret.is_symlink(),'FOLDER_LINK')
    before,after,net,bill=(folder/k for k in FILES)
    out=dict(case=n,issues=[],decision='BLOCKED',release=False,nativeDRC='UNKNOWN')
    def attempt(key,fn):
        try:
            out[key]=fn()
        except Exception as e:
            out['issues'].append(key+' '+type(e).__name__+' '+str(e)[:160])
    attempt('before',lambda:snapshot(before,src,d,row,False))
    if early:
        if not out['issues']:
            out['decision']='BEFORE_CAPTURED'
        return out
    attempt('after',lambda:snapshot(after,src,d,row,True))
    attempt('source',lambda:validate_net(net,row,d,cfg['oldProjects'],out))
    attempt('bill',lambda:validate_bom(bill,row,d,out))
    def cross():
        check(sha(before)!=sha(after),'DUPLICATE_SNAPSHOT')
        a=check_symbols(before,net)
        check(a==check_symbols(after,net) and len(a)==len(row['bindings']),'SYMBOL_DRIFT')
        for p in (before,after):
            check(not delta(pcb_of(docs(p)),parts(net)),'FIELD_DIFF')
            r=compare(n,p,net,pin_map=expected(d['board']))
            check(r['netCheck']=='MATCH' and not r['diff'],'PIN_DIFF')
        return dict(nativeChannels=len(a),symbols=len(a),pinNets='MATCH')
    if all(k in out for k in ('before','after','source')):
        attempt('cross',cross)
    else:
        out['cross']='NOT_RUN'
    out['captures']=[k for k in OPTIONAL if k.startswith('drc') and (folder/k).is_file()]
    if not out['issues']:
        out['decision']=PASS
    return out


def batch(root,ret):
    groups={n:evaluate(root,ret,n) for n in NAMES}
    for n,g in groups.items():
        if g.get('projectHash') and any(other!=n and x.get('projectHash')==g['projectHash'] for other,x in groups.items()):
            g['decision']='BLOCKED'
            g['issues'].append('REUSED_PROJECT_ID')
    return dict(groups=groups,nativeDRC='UNKNOWN',release=False,s87='HISTORY_INCOMPLETE')


def init(root,ret):
    check(not ret.exists() and not (root/'Muse_return_S810.zip').exists(),'USE_FRESH_DIRECTORY')
    for n in NAMES:
        _,row,_,_=baseline(root,n)
        print(n,row['geometry']['segments'],'segments',row['file'])
    ret.mkdir()
    for n in NAMES:
        (ret/n).mkdir()
    copyfile(root/'01_review.txt',ret/'01_review.txt')
    print('INPUTS_MATCH READY',ret.name)


def pack(root,ret):
    target=root/'Muse_return_S810.zip'
    check(ret.is_dir() and not ret.is_symlink() and not target.exists(),'NEW_FOLDER_REQUIRED')
    report=batch(root,ret)
    data={'check.json':(json.dumps(report,indent=2)+'\n').encode()}
    for name in ['01_review.txt']+[n+'/'+k for n in NAMES for k in FILES+OPTIONAL]:
        f=ret/name
        if not f.exists():
            continue
        require(f)
        check(f.resolve().is_relative_to(ret.resolve()),'LINK')
        data[name]=f.read_bytes()
    check(data.get('01_review.txt',b'').strip() and data['01_review.txt']!=(root/'01_review.txt').read_bytes(),
          'FILL_REVIEW_FIRST')
    with zipfile.ZipFile(target,'x',8) as z:
        for k,v in data.items():
            z.writestr('return810/'+k,v)
    with zipfile.ZipFile(target) as z:
        check(z.testzip() is None and all(z.read('return810/'+k)==v for k,v in data.items()),'PACK_VERIFY')
    for n,g in report['groups'].items():
        print(n,g['decision'],g['issues'])
    print(target.name,len(data),'files',target.stat().st_size,'bytes',sha(target))
    return 0 if all(g['decision']==PASS for g in report['groups'].values()) else 2


def main(root,args):
    ret=root/'return810'
    if args==['start']:
        init(root,ret)
        return 0
    if args==['pack']:
        return pack(root,ret)
    check(len(args)==2 and args[0] in ('before','check') and args[1] in NAMES,'USE start | before CASE | check CASE | pack')
    r=evaluate(root,ret,args[1],args[0]=='before')
    print(json.dumps(r,indent=2))
    return 2 if r['issues'] else 0


if __name__=='__main__':
    try:
        sys.exit(main(Path(__file__).resolve().parents[2],sys.argv[1:]))
    except Exception as err:
        print('BLOCKED',str(err)[:200],file=sys.stderr)
        sys.exit(2)
