"""Subcircuit checks only. No vendor, firmware, tolerance or thermal models."""
from generate import *
import subprocess,re
def simulate(b,path):
    q=b['request'];n=q['id']
    parts={p['ref']:p for p in b['parts']}
    def passive(ref):
        p=parts[ref]
        return ref+' '+' '.join('0' if x['net']=='GND' else x['net'] for x in p['pads'])+' '+p['value']
    c=['* CostPilot S7 / '+n+' / idealized subcircuit, no vendor models']
    target=b['metrics']['result']
    if n=='RC':
        label='RC_AC_Hz';unit='Hz'
        c+=['Vin IN 0 DC 0 AC 1',passive('R1'),passive('C1'),'.ac dec 200 10 1meg','.control','run','let response=mag(v(out))','meas ac result when response=0.70710678 fall=1','quit','.endc']
    elif n=='TIMER':
        label='555_RC_hysteresis_Hz';unit='Hz'
        c+=['VCC 5V 0 5',passive('R1'),passive('R2'),passive('C1'),'S1 DIS 0 TIM 0 SW1','.model SW1 SW(Ron=1 Roff=1e10 Vt=2.5 Vh=0.8333333333)','.ic v(TIM)=0','.tran 0.1m 4 uic','.meas tran period TRIG v(TIM) VAL=2.5 RISE=2 TARG v(TIM) VAL=2.5 RISE=3',".meas tran result param='1/period'"]
    elif n=='AMP':
        label='ideal_VCVS_gain';unit='V/V'
        c+=['Vin IN 0 '+str(q['signal']),passive('R1'),passive('R2'),'E1 OUT 0 IN FB 1e6','.tran 1u 10u','.meas tran value FIND v(OUT) at=5u',f".meas tran result param='value/{q['signal']}'"]
    elif n=='LED':
        label='fixed_Vf_current_mA';unit='mA'
        c+=['Vin VIN 0 '+str(q['vin']),passive('R1'),'Vdiode ANODE 0 '+str(q['vf']),'.tran 1u 10u','.meas tran value FIND i(Vdiode) at=5u',".meas tran result param='value*1000'"]
    elif n=='MCU':
        label='reset_pullup_mA';unit='mA';target=q['vin']/10
        c+=['Vs VCC 0 '+str(q['vin']),passive('R1'),'Vreset RESET 0 0','.tran 1u 10u','.meas tran value FIND i(Vreset) at=5u',".meas tran result param='value*1000'"]
    else:
        label='idealized_drop_mW';unit='mW'
        c+=['Vs VIN 0 '+str(q['vin']),f"Vdrop VIN VOUT {q['vin']-q['vout']}",f"Iload VOUT 0 {q['mA']}m",passive('C1'),passive('C2'),'.tran 1u 10u','.meas tran value FIND i(Vdrop) at=5u',f".meas tran result param='value*1000*{q['vin']-q['vout']}'"]
    (path/'model.cir').write_text('\n'.join(c+['.end','']))
    proc=subprocess.run(['ngspice','-n','-b','model.cir'],cwd=path,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=25)
    (path/'ngspice.log').write_text(proc.stdout)
    values=re.findall(r'^result\s*=\s*([-+.eE\d]+)',proc.stdout,re.M)
    need(not proc.returncode and len(values)==1 and abs(float(values[0])/target-1)<.005,'SPICE_CHECK '+n)
    save(path/'simulation.json',dict(scope=label,unit=unit,expected=target,measured=float(values[0]),vendorModel=False,release=False))
if __name__=='__main__':
    root=Path(sys.argv[1])
    for q in specs:
        path=root/q['id']
        simulate(read(path/'routes.json')['board'],path)
        print(q['id'],read(path/'simulation.json'))
