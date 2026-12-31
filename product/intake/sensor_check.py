"""Independent ngspice reference checks for the AHT20 dynamic model (no external decks)."""
import math,sys,json
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str((here/'CostPilot' if (here/'CostPilot').is_dir() else here.parents[1])/'brain'))
import aht20_model as model
import module_bench
from intake_files import need

def reference(fault=False):
    steps=model.transient()
    deck=['AHT20 equivalent response: 1 V per C or %RH, no silicon parameters']
    limits={}
    for node,initial,target,tau,observations,key in [
        ('humidity',30,70,8,steps['humidity'],'rh'),
        ('fast',20,30,5,steps['thermal'][:4],'temperature'),
        ('slow',20,30,30,steps['thermal'][4:],'temperature')]:
        # Unit capacitor is just a state variable. R*C equals the specified time constant.
        seconds=4 if fault and node=='humidity' else tau
        deck.extend([f'V{node} i{node} 0 PWL(0 {initial} 1 {initial} 1.00001 {target})',
                     f'R{node} i{node} {node} {seconds}',f'C{node} {node} 0 1'])
        for row in observations[1:]:
            n=node+'_'+str(row['elapsedS'])
            deck.append(f".meas tran {n} find v({node}) at={1+row['elapsedS']}")
            # Software cross-check tolerance, not an AHT20 accuracy specification.
            limits[n]=[row[key]-.002,row[key]+.002]
    netlist='\n'.join(deck+['.tran 0.01 152','.end',''])
    report=dict(scope='EQUIVALENT_TRANSIENT',circuit=netlist,limits=limits,
                release=False,siliconVerified=False)
    return module_bench.measure(report,netlist,limits,False)

def check():
    good=reference()
    need(good['status']=='PASS' and len(good['values'])==10,'AHT20 reference failed: '+str(good.get('status')))
    bad=reference(True)
    need(bad['status']=='BLOCKED' and bad['exitCode']==0 and 'humidity_8' in bad['failed']
         and all(k.startswith('humidity_') for k in bad['failed']),'wrong humidity time constant not caught')
    return dict(response=model.transient(),nominal=good,wrongTau=bad,release=False)

if __name__=='__main__':
    result=check()
    with Path(sys.argv[1]).open('x',encoding='utf8') as f:
        json.dump(result,f,indent=2)
    print('PASS 10 transient points | wrong humidity tau rejected | release=false')
