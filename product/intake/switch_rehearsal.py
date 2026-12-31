"""Dedicated independent two-switch rehearsal, never a real customer approval."""
from pathlib import Path
import sys,io,zipfile,json,math
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here/'CostPilot/brain'),str(here.parents[1]/'brain')]
import review_flow as flow
from module_bench import number
from intake_files import need

def bench(board):
    by={p['ref']:p for p in board['parts']}
    wiring={'J1':'V33 GND OPEN CLOSE','J2':'RAW_A GND RAW_B','R1':'V33 RAW_A','R2':'V33 RAW_B',
            'R3':'RAW_A OPEN','R4':'RAW_B CLOSE','C1':'OPEN GND','C2':'CLOSE GND','C3':'V33 GND'}
    need(set(wiring)==set(by),'wrong case')
    for ref,nets in wiring.items():
        need(by[ref]['map']=={str(i):n for i,n in enumerate(nets.split(),1)},'wiring '+ref)
    v={r:number(r,a['value']) for r,a in by.items() if r[0] in 'RC'}
    deck=['Dual switch release, high impedance logic input','Vdd vdd 0 3.3','Vgate gate 0 pulse(3.3 0 1m 10n 10n 12m 24m)',
          '.model closed SW(Ron=0.01 Roff=1e12 Vt=1.6 Vh=0.01)',f"C3 vdd 0 {v['C3']}"]
    limits={}
    for i in [1,2]:
        ra,rb,c=v['R'+str(i)],v['R'+str(i+2)],v['C'+str(i)]
        deck.extend([f'R{i} vdd raw{i} {ra}',f'R{i+2} raw{i} out{i} {rb}',f'C{i} out{i} 0 {c}',
                     f'S{i} raw{i} 0 gate 0 closed',
                     f'.meas tran rise{i} trig v(out{i}) val=0.33 rise=1 targ v(out{i}) val=2.97 rise=1',
                     f'.meas tran low{i} find v(out{i}) at=0.5m',
                     f'.meas tran high{i} find v(out{i}) at=9m'])
        t=math.log(9)*(ra+rb)*c
        limits.update({f'rise{i}':[t*.99,t*1.01],f'low{i}':[0,.01],f'high{i}':[3.28,3.31]})
    return '\n'.join(deck+['.tran 1u 10m','.end','']),limits

def main():
    from module_bench import measure
    result,data=flow.replay(json.loads((here/'switch.json').read_bytes()),'把 R1 从 10k 改为 4.7k')
    result.update(case='INTERNAL_SWITCH_REHEARSAL',realCustomer=False)
    for tag,state in zip(('before','after'),result['states']):
        with zipfile.ZipFile(io.BytesIO(data[tag+'/review.zip'])) as z:
            board=json.loads(z.read('Reports/board.json'))
        need(board['digest']==state['digest'],'wrong board')
        circuit,bounds=bench(board)
        sim=measure(dict(board=board['digest'],release=False,electricalPass=False),circuit,bounds,False)
        need(sim['status']=='PASS','switch reference test '+str(sim))
        state['simulation']=sim
        data[tag+'/test.cir']=circuit.encode()
        print(tag,sim['values'])
    x,y=[s['simulation']['values'] for s in result['states']]
    need(y['rise1']<x['rise1']*.55 and abs(y['rise2']-x['rise2'])<1e-6,'channel change')
    data['report.json']=json.dumps(result,ensure_ascii=False,indent=2).encode()
    with zipfile.ZipFile(sys.argv[1],'x',zipfile.ZIP_DEFLATED) as z:
        for k,v in sorted(data.items()):z.writestr(k,v)
    print('Internal switch rehearsal PASS | stale quote blocked | native NOT_RUN | release=false')
if __name__=='__main__':main()
