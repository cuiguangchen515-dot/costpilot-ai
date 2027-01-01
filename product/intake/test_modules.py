"""Replay the four optional low-speed modules from source or a packaged runtime."""
import base64, itertools, json, os, sys, argparse, hashlib
from pathlib import Path
from unittest.mock import patch

args=argparse.ArgumentParser()
args.add_argument('runtime',type=Path)
args.add_argument('output',type=Path)
args.add_argument('--only',choices=['small','large','mixed','negative','offline'])
a=args.parse_args()
sys.path.insert(0,str(a.runtime.resolve()/'brain'))
import custom_board as cb, intake
out=a.output
out.mkdir(exist_ok=True,parents=True)
keys=['supply','thermistor','sink','rx5']  # Preserve the archived eight-module fixture.
def save(name,x):
    (out/name).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def request(spec,action='build'):
    return intake.handle(json.dumps(dict(op='custom',action=action,spec=spec)).encode())
def check(selected,name,spec=None):
    if spec is None:
        spec=cb.modules(list(selected))
        assert spec==cb.modules(list(reversed(selected)))
    r=request(spec)
    assert r['status']=='OK',r.get('reason')
    b=r['board']
    c=r['checks']
    q=c['routing']
    sim=c['simulation']
    mixed=name=='mixed'
    assert sim['status']==('PARTIAL' if mixed else 'PASS')
    assert sim['electricalPass']==(not mixed) and not sim['unmodeled'] and sim['referencePass']
    assert set(sim['modeled']).isdisjoint(sim['interfaceOnly'])
    assert set(sim['modeled'])|set(sim['interfaceOnly'])=={p['ref'] for p in b['parts']}
    if mixed:
        assert set(sim['interfaceOnly'])=={'J1','J2','U1','J3'} and len(sim['modeled'])==24
        assert len(sim['values'])==34
        assert c['sensor']['protocol']=='PASS' and c['sensor']['hardware']=='NOMINAL_ONLY'
    assert set(sim['models'])==set(selected)
    assert sim['exitCode']==0 and set(sim['limits'])==set(sim['values']) and not sim['failed']
    assert b['release'] is False and b['verifiedSavings'] is None and b['unconnected']==0
    assert not q['remainingLabelConflicts'] and 0<=q['score']<=100
    assert c['digest']==b['digest']==sim['board']==cb.digest(spec)
    assert not cb.quality.clear_labels(b['parts'],b['pads'],b['vias'],(spec['width'],spec['height']))
    assert not any(p['approved'] for p in c['catalog']['rows'])
    if name in ('all','mixed','resize'):
        raw=base64.b64decode(r['nativeFile'])
        assert hashlib.sha256(raw).hexdigest()==b['sha256']
        (out/(name+'.epro2')).write_bytes(raw)
        save(name+'.input.json',spec)
        save(name+'.checks.json',c)
    summary=dict(name=name,models=selected,digest=b['digest'],simulation=sim['status'],
        measured=len(sim['values']),parts=len(b['parts']),pads=len(b['pads']),vias=len(b['vias']),
        unconnected=b['unconnected'],minGap=b['minGap'],routing=q,approved=False,native='NOT_RUN')
    print(name,sim['status'],len(b['parts']),len(b['vias']),q['lengthMm'],q['score'],flush=True)
    return summary

def reject(spec,why,action='build'):
    # Every fault in this suite is resolvable from the netlist or bench.
    # A route or placement failure must not mask the real electrical error.
    with patch.object(cb,'place',wraps=cb.place) as layout, patch.object(cb.rt,'generate',wraps=cb.rt.generate) as router:
        r=request(spec,action)
    layout.assert_not_called()
    router.assert_not_called()
    assert r['status']=='BLOCKED',f"{action}: expected BLOCKED, got {r['status']}"
    assert not {'board','archive','nativeFile','native','checked','comparison'}.intersection(r),'blocked response returned an artifact'
    assert why in r['reason'],f"{action}: expected {why!r}, got {r['reason']!r}"
    print('BLOCKED',action,r['reason'],flush=True)
    return r['reason']

def faults(live):
    spec=cb.modules(['rx5'])
    reasons={}
    with patch.dict(os.environ,NGSPICE_BIN='missing-engine'):
        reasons['missing']=reject(spec,'ngspice')
    for orig,bad,why in [('10k','0R','范围'),('10k','10m','单位'),('TX5 RX33,,,','GND RX33,,,','网络'),
                         ('CP-T','CP-X','标识'),('CP-T','USER','标识'),('R17,20k,0603','R17,20k,0805','脚序')]:
        reasons[bad]=reject(dict(spec,csv=spec['csv'].replace(orig,bad)),why)
    old=cb.modules(['rc'])
    with patch.dict(os.environ,NGSPICE_BIN='missing-engine'):
        reject(old,'ngspice')
    if live:
        assert request(old)['checks']['simulation']['status']=='PASS'
    unrelated={k:v for k,v in cb.EXAMPLES[0].items() if k!='title'}
    sim=request(unrelated)['checks']['simulation']
    assert sim['status']=='NO_MODEL' and sim['electricalPass'] is False
    for value,pkg in [('90k','GEN_0603'),('10k','GEN_0402'),('10K','GEN_0603')]:
        assert cb.catalog.suggest(dict(ref='R1',package=pkg,value=value))['status']=='UNBOUND'
    assert cb.catalog.suggest(dict(ref='U1',package='GEN_AHT20',value='AHT20'))['status']=='LIFECYCLE_HOLD'
    assert cb.catalog.suggest(dict(ref='R1',package='GEN_0603',value='10k'))['code']=='C25804'
    if live:
        for key,old,new,metric in [('supply','10u','1u','avdd_pp'),('thermistor','10k,','36k,','temp_dc'),
                            ('sink','R15,1k','R15,36k','sink_a'),('rx5','10k','36k','rx33_dc')]:
            v=cb.modules([key])
            wrong=dict(v,csv=v['csv'].replace(old,new))
            reasons[key]=reject(wrong,metric)
        mixed=cb.modules(['rc','sensor','led','uart']+keys)
        for token,new,why in [('R1,1k,','R1,36k,','filt_pp'),('R2,RS-03K4701FT','R2,1k','sda_low'),
                ('R3,RS-03K4701FT','R3,1k','scl_low'),('R6,1k,','R6,36k,','led_on_a'),
                ('R7,100R,','R7,1k,','tx_load'),('R8,100R,','R8,1k,','rx_load'),
                ('C1,100n','C1,1u','bias1_pp_a'),('C3,10u','C3,1u','bias3_pp_a'),
                ('J2,UART-HDR','J2,OTHER','J2 · 混合板器件模型不符')]:
            assert mixed['csv'].count(token)==1,token
            fault=dict(mixed,csv=mixed['csv'].replace(token,new))
            reasons[why]=reject(fault,why)
            for action in ('verify','compare','native'):
                assert reject(fault,why,action)==reasons[why]
            if why=='bias3_pp_a':
                # The original 0805 C3 mutation must really run ngspice.
                projection=cb.electrical_input(cb.parse(fault)[1])
                report=cb.bench.simulate(dict(parts=projection,digest=cb.digest(fault)),cb.modules)
                assert report['exitCode']==0 and report['status']=='BLOCKED'
                assert why in report['failed'] and 0<report['values'][why]<report['limits'][why][0]
                print('C3 measured', report['values'][why], 'required',report['limits'][why])
                broken=dict(fault,csv=fault['csv'].replace('V33 SDA,,,','V33 LOST,,,'))
                reject(broken,'单端网络')
                with patch.dict(os.environ,NGSPICE_BIN='missing-engine'):
                    reject(fault,'ngspice')
        # These two gates must use an invalid RX divider regardless of loop order.
        bad_rx=dict(spec,csv=spec['csv'].replace('R16,10k,','R16,36k,'))
        for action in ['verify','compare']:
            reasons[action]=reject(bad_rx,'rx33_dc',action)
        assert len(reasons)==22,sorted(reasons)
    print('rejected',len(reasons),flush=True)
    return reasons

if not __debug__:
    raise SystemExit('Do not disable assertions')
def run_mode(mode):
    if mode in ('negative','offline'):
        rows=faults(mode=='negative')
    elif mode=='mixed':
        combo=['rc','led','uart','sensor']+keys
        new=dict(cb.modules(['supply','thermistor','rx5']),width=47,height=31,qty=57)
        new['csv']=new['csv'].replace(',5,17,90',',6,15,90')
        rows=[check(combo,'mixed'),check(['supply','thermistor','rx5'],'resize',new)]
    else:
        rows=[check(k,'all' if n==4 else '-'.join(k)) for n in ((1,2) if mode=='small' else (3,4))
              for k in itertools.combinations(keys,n)]
    save(mode+'.json',rows)
if __name__=='__main__':
    failures=[]
    for mode in ([a.only] if a.only else ['small','large','mixed','negative']):
        try:
            run_mode(mode)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            failures.append(dict(mode=mode,error=str(exc)))
    save('summary',dict(failures=failures,modes=[a.only] if a.only else ['small','large','mixed','negative'],
                        release=False))
    if failures:
        raise SystemExit(1)
    print('BOARD MODULE CHECK MATCH | review only | release=false')
