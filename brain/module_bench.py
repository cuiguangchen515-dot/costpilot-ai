"""Opt-in low-speed benches. No user text is passed to SPICE."""
import math, os, re, shutil, subprocess, tempfile
from pathlib import Path
from intake_files import need

# Independent reference design contracts, locked connector and pin order.
GROUPS = {
    'supply': ('P', ['AVDD'], [
        ('R10','100R','0603','V33 AVDD'), ('C10','10u','0805','AVDD GND')]),
    'thermistor': ('N', ['TEMP'], [
        ('R11','10k','0603','V33 TEMP'), ('R12','NTC10k-B3435','0603','TEMP GND'),
        ('C11','100n','0603','TEMP GND')]),
    'sink': ('D', ['CTRL','DOUT'], [
        ('R13','1k','0603','CTRL G'), ('R14','100k','0603','G GND'),
        ('Q10','NMOS-GSD','SOT23','G:G S:GND D:DOUT'), ('R15','1k','0603','V33 DOUT')]),
    'rx5': ('T', ['TX5','RX33'], [
        ('R16','10k','0603','TX5 RX33'), ('R17','20k','0603','RX33 GND')]),
}

def group(keys):
    code, ports, rows = '', ['V33','GND'], []
    for key, (tag, names, items) in GROUPS.items():
        if key in keys:
            code += tag
            ports.extend(names)
            rows.extend(items)
    if code=='T':
        ports.remove('V33')
    return [('J3','CP-'+code,'HDR'+str(len(ports)),' '.join(ports))]+rows

def extend(keys, header, previous):
    mixed = bool(previous)
    x = 61 if mixed else 5
    rows = [header]+previous
    for ref, val, pkg, pins in group(keys):
        rows.append(','.join((ref,val,pkg,pins)) + (f',{x},17,90' if ref=='J3' else ',,,'))
    return dict(width=66 if mixed else 44,height=34,qty=100,csv='\n'.join(rows))

def executable():
    override=os.getenv('NGSPICE_BIN')
    if override:
        p=Path(override)
        return str(p) if p.is_absolute() and p.is_file() else None
    local=Path.home()/'.costpilot-tools/ngspice-env/Library/bin/ngspice_con.exe'
    if local.is_file():
        return str(local)
    for name in ('ngspice_con','ngspice'):
        p=shutil.which(name)
        if p and Path(p).is_absolute():
            return p

def number(ref, value):
    cap=ref.startswith('C')
    m=re.fullmatch(r'(\d+(?:\.\d+)?)([pnµu]F?|[RkM]?Ω?)',value)
    need(m and bool(m[2][:1] in ('p','n','µ','u'))==cap,ref+' · 模型值或单位不支持')
    scale={'p':1e-12,'n':1e-9,'u':1e-6,'µ':1e-6,'M':1e6,'k':1e3}
    v=float(m[1])*scale.get(m[2][:1],1)
    need(1e-12<=v<=.001 if cap else 1<=v<=1e7,ref+' · 超出模型范围')
    return v

def generate(parts):
    by={p['ref']:p for p in parts}
    label=by.get('J3',{}).get('value','')
    # Recognize partial edits too. Never silently downgrade a damaged bench.
    tagged=any(re.fullmatch(r'CP-[PNDT]{1,4}',p['value']) and p['ref'][0]=='J' for p in parts)
    edited=any(ref in by and net in by[ref]['map'].values()
               for ref,net in [('R10','AVDD'),('R11','TEMP'),('Q10','DOUT'),('R16','RX33')])
    # Treat a changed tag as a damaged board when both original resistors /
    # driver and connector signal names remain. Avoid reserving arbitrary CP- names.
    known_ports={'AVDD','TEMP','DOUT','RX33'}
    if not tagged and not (edited and known_ports.intersection(by.get('J3',{}).get('map',{}).values())):
        return None
    keys=[k for k,v in GROUPS.items() if v[0] in label[3:]]
    expected=group(keys)
    need(keys and label==expected[0][1],'J3 · 仿真模块标识不完整，请重新组合')
    vals={}
    for ref,val,pkg,pins in expected:
        a=by.get(ref)
        pinmap={str(i):n.split(':')[-1] for i,n in enumerate(pins.split(),1)}
        need(a and a['package']=='GEN_'+pkg and a['map']==pinmap,ref+' · 模块封装或脚序已变，无法套用模型')
        if ref[0] in 'RC' and ref!='R12':
            vals[ref]=number(ref,a['value'])
        else:
            need(a['value']==val,ref+' · 型号与模型不符')
    covered={r[0] for r in expected}
    other=sorted(set(by)-covered)
    signals={n for ref in covered for n in by[ref]['map'].values()}-{'V33','GND'}
    need(not any(signals & set(by[r]['map'].values()) for r in other),'模块信号有额外负载，不能套用空载模型')
    deck=['CostPilot reference benches, 25 C','.temp 25']
    limits={}
    def metric(key,fn,node,lo,hi,start=12,end=16):
        limits[key]=[lo,hi]
        deck.append(f'.meas tran {key} {fn} {node} from={start}m to={end}m')
    def channel(name,dc,vo,current,ripple):
        metric(name+'_dc','avg',f'v({name})',*vo)
        metric(name+'_source_a','avg',f'i(v{name})',-current[1],-current[0])
        metric(name+'_pp','pp',f'v({name})',*ripple)
        # DC transfer ratio, distinct from the 1 kHz ripple transfer.
        limits[name+'_gain']=[v/dc for v in vo]
    if 'supply' in keys:
        deck += ['Vavdd vs 0 sin(3.3 0.01 1k)',f"R10 vs avdd {vals['R10']}",
                 f"C10 avdd 0 {vals['C10']}",'Iload avdd 0 1m']
        channel('avdd',3.3,(3.18,3.22),(.00097,.00103),(.0026,.0038))
    if 'thermistor' in keys:
        deck += ['Vtemp vt 0 sin(3.3 0.01 1k)',f"R11 vt temp {vals['R11']}",
                 'R12 temp 0 10000',f"C11 temp 0 {vals['C11']}"]
        channel('temp',3.3,(1.61,1.69),(.000155,.000175),(.0025,.0036))
    if 'rx5' in keys:
        deck += ['Vrx33 tx5 0 sin(5 0.01 1k)',f"R16 tx5 rx33 {vals['R16']}",
                 f"R17 rx33 0 {vals['R17']}"]
        channel('rx33',5,(3.25,3.40),(.000155,.00018),(.0125,.014))
    if 'sink' in keys:
        deck += ['Vdrive vd 0 3.3','Vctrl ctrl 0 pulse(0 3.3 8m 1u 1u 10m 20m)',
                 f"R13 ctrl gate {vals['R13']}",f"R14 gate 0 {vals['R14']}",
                 f"R15 vd dout {vals['R15']}",'M10 dout gate 0 0 idealn W=100u L=1u',
                 '.model idealn NMOS(level=1 vto=1.4 kp=0.001)']
        metric('dout_high','avg','v(dout)',3.25,3.35,3,7)
        metric('dout_low','avg','v(dout)',-.01,.1)
        metric('idle_a','avg','i(vdrive)',-1e-6,1e-9,3,7)
        metric('sink_a','avg','i(vdrive)',-.0035,-.003)
        metric('gate_v','avg','v(gate)',3.20,3.29)
    return keys,other,'\n'.join(deck+['.tran 2u 16m','.end','']),limits

def simulate(board):
    bench=generate(board['parts'])
    report=dict(board=board['digest'],release=False,electricalPass=False,status='NO_MODEL',
                models=[],unmodeled=[p['ref'] for p in board['parts']])
    if bench is None:
        return report
    keys,other,circuit,bounds=bench
    report.update(models=keys,unmodeled=other,limits=bounds,circuit=circuit)
    exe=executable()
    if not exe:
        report.update(status='NOT_INSTALLED')
        return report
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp,'test.cir').write_text(circuit,encoding='ascii')
        try:
            run=subprocess.run([exe,'-n','-b','test.cir'],cwd=tmp,stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except (OSError,subprocess.TimeoutExpired):
            return dict(report,status='ENGINE_ERROR')
    log=run.stdout.decode('utf8','replace')
    values={}
    for key in bounds:
        if key.endswith('_gain'):
            node=key[:-5]
            if node+'_dc' in values:
                values[key]=values[node+'_dc']/(5 if node=='rx33' else 3.3)
            continue
        m=re.search(r'(?mi)^\s*'+key+r'\s*=\s*([+-]?\d*\.?\d+(?:e[+-]?\d+)?)\s',log)
        if m and math.isfinite(float(m[1])):
            values[key]=float(m[1])
    failed=[k for k,(lo,hi) in bounds.items() if k not in values or not lo<=values[k]<=hi]
    ok=not failed and run.returncode==0 and not re.search(r'(?im)^\s*(?:fatal|error|warning:.*failed)',log)
    report.update(status=('PARTIAL' if other else 'PASS') if ok else 'BLOCKED',
        electricalPass=ok and not other,values=values,failed=failed,exitCode=run.returncode)
    return report
