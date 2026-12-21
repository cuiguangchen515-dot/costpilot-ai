"""Read-only checks, independent per stage. No inference of DRC from exports."""
from native86 import *

def evaluate(base,name,f,*,verifier=verify,stem='CP86_',sheet_check=None):
    out=dict(trial=name,decision='BLOCKED',release=False,nativeDRC='UNKNOWN',issues=[])
    issues=out['issues']
    if not f.is_dir() or not any(f.iterdir()):
        out['decision']='NO_EVIDENCE'
        return out
    def attempt(label,fn):
        try:out[label]=fn()
        except Exception as e:issues.append(label+' '+type(e).__name__+' '+str(e)[:120])
    verifier(base,name)
    catalog=read(base/'registry.json')
    entry=catalog['cases'][name]
    folder=base/'proof'/name;d=read(folder/'routes.json');want=expected(d['board'])
    a=f/'before.epro2';p=f/'after.epro2';e=f/'schematic.enet'
    out['files']={x.name:sha(x) for x in sorted(f.iterdir()) if x.is_file() and x.suffix.lower() in
                  ('.epro2','.enet','.xlsx','.pdf','.png','.jpg','.jpeg','.webp')}
    out['screenshotsOrPDF']=[x for x in out['files'] if Path(x).suffix.lower() in ('.png','.pdf','.jpg','.jpeg','.webp')]
    def identity():
        t=title(a);prefix=stem+name
        check(t==title(p) and (t==prefix or t.startswith(prefix+'_')),'CASE_TITLE')
        check(sha(a)!=entry['sha256'] and sha(p)!=entry['sha256'],'INPUT_AS_EXPORT')
        check(sha(a)!=sha(p),'IDENTICAL_EXPORTS_REQUIRE_REVIEW')
        first=docs(a);last=docs(p)
        for kind in ('SCH_PAGE','PCB'):
            check({k for k in first if k[0]==kind}=={k for k in last if k[0]==kind},'DOC_DRIFT')
        for kind in ('COMPONENT','VIA','LINE','POUR','POLY','PAD_NET','NET','RULE','RULE_SELECTOR'):
            check(unique(items(pcb_of(first),kind))==unique(items(pcb_of(last),kind)),'DRIFT_'+kind)
        return t
    def enet():
        state=net_profile(e)
        check(state['profile']=='SCH_FIELDS_PRESENT','NOT_SCH')
        check(fingerprint(e) not in catalog['oldProjects'],'OLD_PROJECT')
        check(set(read(e)['designRule']['netRule'])==set(want.values()),'ENET_NAMES')
        en=parts(e)
        check(set(en)==set(entry['bindings']),'REFS')
        for ref,s in en.items():
            check(all(s.get(k)==val for k,val in entry['bindings'][ref].items()),'SOURCE_DRIFT '+ref)
            check(s.get('Add into BOM')==s.get('Convert to PCB')=='yes','FLAGS '+ref)
        return state
    def pins():
        r=compare(name,p,e,pin_map=want)
        if r['netCheck']!='MATCH':issues.append('PIN_NET')
        return r
    def symbols():
        rails=rail_map(folder,want) if name=='LDO2' else {}
        before=check_symbols(a,e,rails=rails);after=check_symbols(p,e,rails=rails)
        check(before==after,'SYMBOL_DRIFT')
        check(not delta(pcb_of(docs(p)),parts(e)),'FIELD_DIFF')
        return dict(devices=len(after),rails=len(rails))
    attempt('identity',identity)
    attempt('before',lambda:geometry(docs(a),d,entry['bindings'],filled=None))
    attempt('after',lambda:geometry(docs(p),d,entry['bindings'],filled=True))
    if sheet_check is not None:
        attempt('beforeSheet',lambda:sheet_check(docs(a),d,entry['bindings']))
        attempt('afterSheet',lambda:sheet_check(docs(p),d,entry['bindings']))
    attempt('source',enet)
    attempt('pins',pins)
    attempt('symbols',symbols)
    attempt('bom',lambda:bom(f/'bom.xlsx',d['board'],parts(e)))
    attempt('pair',lambda:inspect_pair(f,out,issues,{}) or 'CHECKED')
    if not issues:out['decision']='FILES_MATCH_PENDING_WEB_EVIDENCE'
    return out

def batch(base,ret,*,nameset=NAMES,**options):
    groups={};seen={}
    for name in nameset:
        result=evaluate(base,name,ret/name,**options)
        groups[name]=result
        if result.get('projectHash'):seen.setdefault(result['projectHash'],[]).append(name)
    for names in seen.values():
        if len(names)>1:
            for n in names:
                groups[n]['issues'].append('REUSED_PROJECT')
                groups[n]['decision']='BLOCKED'
    return dict(groups=groups,release=False,nativeDRC='SEE_OPERATOR_RECORDS')
if __name__=='__main__':
    result=batch(Path(__file__).resolve().parents[2],Path(sys.argv[1]))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    sys.exit(0 if all(x['decision']=='FILES_MATCH_PENDING_WEB_EVIDENCE' for x in result['groups'].values()) else 2)
