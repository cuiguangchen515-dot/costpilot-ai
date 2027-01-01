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
    'invert': ('I', ['DIN','INV'], [
        ('R18','10k','0603','DIN GI'), ('R19','100k','0603','GI GND'),
        ('Q11','NMOS-GSD','SOT23','G:GI S:GND D:INV'), ('R20','4.7k','0603','V33 INV')]),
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

def host_rail(keys,v,deck,metric):
    """One connected J1 fixture, in addition to the isolated fault probes.
    All values come from the pin-validated netlist. No layout parasitics.
    """
    deck.extend(['Vfeed ext 0 sin(3.3 10m 1k)','Rfeed ext rail .35',
                 f"Cboard rail 0 {v['C1']}",'Vmeter rail load 0'])
    # A 1 GΩ path represents the unloaded host connector.
    deck.append('Rprobe load 0 1G')
    if 'rc' in keys:
        deck.extend(['Eain sig 0 rail 0 .5',f"Rin sig filtered {v['R1']}",
                     f"Cin filtered 0 {v['C2']}"])
        metric('board_filtered_pp','pp','v(filtered)',.0076,.0093)
        metric('board_filtered_dc','avg','v(filtered)',1.63,1.67)
    if 'sensor' in keys:
        # Bounded current scenario, not a silicon model. Two open drains.
        deck.extend([f"Cbypass load 0 {v['C3']}",
                     'Idevice load 0 pulse(1u 800u 4m 10u 10u 9m 20m)',
                     '.model bus_sw SW(Ron=30 Roff=1G Vt=1.6 Vh=0.1)'])
        for r,n,delay in [('R2','data',5),('R3','clk',6)]:
            deck.extend([f'R{n} load {n} {v[r]}',f'C{n} {n} 0 100p',
                         f'Vctl{n} ctl{n} 0 pulse(0 3.3 {delay}m 1u 1u 4m 20m)',
                         f'S{n} {n} 0 ctl{n} 0 bus_sw'])
            metric('board_'+n+'_low','max',f'v({n})',0,.1,7,8)
            metric('board_'+n+'_high','min',f'v({n})',3.24,3.35)
    if 'led' in keys:
        deck.extend(['Ectrl control 0 en 0 1',f"Rctrl control gate_b {v['R4']}",
                     f"Rdown gate_b 0 {v['R5']}",f"Rled load anode {v['R6']}",
                     'Dled anode cathode red','Mled cathode gate_b 0 0 ledn W=100u L=1u'])
        metric('board_led_on','max','v(cathode)',-.01,.06)
        metric('board_led_off','min','v(cathode)',1,3.4,3,5)
    if 'uart' in keys:
        for ref,n in [('R7','txb'),('R8','rxb')]:
            deck.extend([f'Vstim{n} stim{n} 0 pulse(0 1 8m 1u 1u 10m 20m)',
                         f'B{n} drv{n} 0 v=v(rail)*v(stim{n})',f'R{n} drv{n} {n} {v[ref]}',
                         f'Rterm{n} {n} 0 10k',f'Cline{n} {n} 0 100p'])
            metric('board_'+n+'_low','max',f'v({n})',-.01,.01,3,7)
            metric('board_'+n+'_high','min',f'v({n})',3.24,3.29)
    metric('board_rail_min','min','v(rail)',3.27,3.30,2,16)
    metric('board_rail_max','max','v(rail)',3.30,3.32,2,16)
    metric('board_rail_pp','pp','v(rail)',.018,.026,2,16)
    metric('board_feed_peak_a','min','i(vfeed)',-.005,-.000004,2,16)
    # Use an integer number of cycles, spanning simultaneous sensor + LED load.
    nominal=(.0015 if 'led' in keys else 0)+(.0008 if 'sensor' in keys else 0)
    metric('board_draw_a','avg','i(vmeter)',nominal*.80-2e-6,nominal*1.2+2e-6,10.5,12.5)

def legacy_bench(by, remaining, module_rows, deck, metric):
    """Characterize host-side loads only after identifying a supported J1 contract."""
    ports=by.get('J1',{}).get('map',{}).values()
    keys=[key for key,signals,refs in (
        ('rc',{'AIN','FILT'},{'R1','C2'}),('sensor',{'SCL','SDA'},{'U1','R2','R3','C3'}),
        ('led',{'EN'},{'Q1','R4','R5','R6','D1'}),('uart',{'TX','RX'},{'R7','R8','J2'}))
        if signals.intersection(ports) or refs.intersection(remaining)]
    if not keys or not module_rows or ('J1' not in by and not {'C1','U1','J2','Q1'}.intersection(remaining)):
        return [],remaining,{}
    expected=module_rows(keys)['csv'].splitlines()[1:]
    covered=set()
    values={}
    for row in expected:
        ref,nom,pkg,pins,*_=row.split(',')
        actual=by.get(ref)
        pinmap={str(i):('' if token=='NC' else token.split(':')[-1])
                for i,token in enumerate(pins.split(),1)}
        if ref=='C3' and actual and (actual['value'],actual['package'])==('100n','GEN_0603'):
            pkg='0603'  # Read back archived samples, flag the missing 10 uF separately.
        need(actual and actual['package']=='GEN_'+pkg and actual['map']==pinmap,
             ref+' · 混合板脚序或连接异常')
        value=actual['value']
        if ref[0] in 'RC':
            values[ref]=4700 if ref in ('R2','R3') and value=='RS-03K4701FT' else number(ref,value)
        else:
            need(value==nom,ref+' · 混合板器件模型不符')
        covered.add(ref)
    other=sorted(set(remaining)-covered)
    signals={v for r in covered for v in by[r]['map'].values()}-{'','V33','GND'}
    need(not any(signals.intersection(by[r]['map'].values()) for r in other),
         '混合板包含未建模信号负载')
    interfaces={'J1':'主机脚序、激励与负载边界'}
    # Test each bypass separately so swapping in a bad capacitor is observable.
    for ref in ('C1','C3'):
        if ref in values:
            node='bias'+ref[1:]
            deck.extend([f'V{node} {node} 0 sin(3.3 0.01 1k)',f'{ref} {node} 0 {values[ref]}'])
            factor=100 if ref=='C3' and by[ref]['package']=='GEN_0805' else 1
            metric(node+'_pp_a','pp',f'i(v{node})',1.05e-5*factor,1.48e-5*factor)
    if 'rc' in keys:
        deck.extend(['Vain ain 0 sin(1.65 0.1 1k)',f"R1 ain filt {values['R1']}",
                     f"C2 filt 0 {values['C2']}"])
        metric('filt_pp','pp','v(filt)',.159,.18)
        metric('filt_dc','avg','v(filt)',1.64,1.66)
        metric('ain_pp_a','pp','i(vain)',.00009,.00012)
    if 'sensor' in keys:
        interfaces['U1']='模拟供电旁路和 SCL/SDA 上拉，另测 A5 数字协议，不含芯片物理精度'
        # Independent bus fixture at 100 pF. Release an ideal current sink at t=8 ms.
        for ref,n in [('R2','sda'),('R3','scl')]:
            deck.extend([f'V{n} v{n} 0 3.3',f'{ref} v{n} {n} {values[ref]}',
                         f'C{n} {n} 0 100p',f'I{n} {n} 0 pulse(0.65m 0 8m 10n 10n 12m 24m)'])
            metric(n+'_low','avg',f'v({n})',.05,.4,3,7)
            metric(n+'_high','avg',f'v({n})',3.25,3.35)
            # Explicit breakpoints bracket the 30% / 70% transition.
            deck.extend([f'.meas tran {n}_rise trig v({n}) val=0.99 rise=1 '
                         f'targ v({n}) val=2.31 rise=1'])
    if 'led' in keys:
        deck.extend(['Vled vl 0 3.3','Ven en 0 pulse(0 3.3 8m 1u 1u 10m 20m)',
                     f"R4 en gl {values['R4']}",f"R5 gl 0 {values['R5']}",
                     f"R6 vl al {values['R6']}",'D1 al kl red',
                     '.model red D(is=1e-18 n=2 rs=5)',
                     'M1 kl gl 0 0 ledn W=100u L=1u','.model ledn NMOS(level=1 vto=1.4 kp=0.001)'])
        metric('led_idle_a','avg','i(vled)',-1e-6,1e-9,3,7)
        metric('led_on_a','avg','i(vled)',-.0018,-.0012)
        metric('led_gate','avg','v(gl)',3.20,3.29)
        metric('led_ctrl_a','avg','i(ven)',-35e-6,-30e-6)
    if 'uart' in keys:
        interfaces['J2']='UART 连接器脚序和双向线路直流压降，未验证协议'
        for ref,n in [('R7','tx'),('R8','rx')]:
            deck.extend([f'V{n} {n} 0 3.3',f'{ref} {n} {n}load {values[ref]}',
                         f'Rload{n} {n}load 0 10k'])
            metric(n+'_load','avg',f'v({n}load)',3.263,3.271)
    if "J3" not in by:
        host_rail(keys,values,deck,metric)
    return keys,other,interfaces

def generate(parts,module_rows=None):
    by={p['ref']:p for p in parts}
    label=by.get('J3',{}).get('value','')
    # Recognize partial edits too. Never silently downgrade a damaged bench.
    tagged=any(re.fullmatch(r'CP-[PNDTI]{1,5}',p['value']) and p['ref'][0]=='J' for p in parts)
    edited=any(ref in by and net in by[ref]['map'].values()
               for ref,net in [('R10','AVDD'),('R11','TEMP'),('Q10','DOUT'),('R16','RX33'),('Q11','INV')])
    # Treat a changed tag as a damaged board when both original resistors /
    # driver and connector signal names remain. Avoid reserving arbitrary CP- names.
    known_ports={'AVDD','TEMP','DOUT','RX33','INV'}
    extended=tagged or (edited and known_ports.intersection(by.get('J3',{}).get('map',{}).values()))
    if extended:
        keys=[k for k,v in GROUPS.items() if v[0] in label[3:]]
        expected=group(keys)
        need(keys and label==expected[0][1],'J3 · 仿真模块标识不完整，请重新组合')
    else:
        j=by.get('J1',{})
        ports=set(j.get('map',{}).values())
        signals={'AIN','FILT','SDA','SCL','TX','RX','EN'}
        if not (module_rows and signals.intersection(ports) and
                (j.get('value')=='HOST' or
                 ({'V33','GND'}<=ports and 'C1' in by and any(
                   ref in by and net in by[ref]['map'].values() and net in ports
                   for ref,net in [('R1','AIN'),('R4','EN'),('R7','TX'),('R2','SDA')])))):
            return None
        need('J3' not in by,'J3 · 额外接口超出基础模型')
        keys,expected=[],[]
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
    if 'invert' in keys:
        # Nominal 3.3 V inverter with a 100 pF fixture. Bound both edges
        # and DC levels. The model is a reference, not a qualified MOSFET.
        deck += ['Vinv vi 0 3.3','Vdin din 0 pulse(0 3.3 4m 1u 1u 6m 20m)',
                 f"R18 din gi {vals['R18']}",f"R19 gi 0 {vals['R19']}",
                 f"R20 vi inv {vals['R20']}",'Cfixture inv 0 100p',
                 'M11 inv gi 0 0 invn W=100u L=1u',
                 '.model invn NMOS(level=1 vto=1.4 kp=0.001)']
        metric('inv_before','avg','v(inv)',3.25,3.35,1,3)
        metric('inv_on','avg','v(inv)',-.01,.05,6,9)
        metric('inv_gate','avg','v(gi)',2.90,3.10,6,9)
        metric('inv_current','avg','i(vinv)',-.00075,-.00065,6,9)
        metric('inv_after','avg','v(inv)',3.25,3.35)
        metric('inv_idle','avg','i(vinv)',-1e-6,1e-9)
        deck.append('.meas tran inv_rise trig v(inv) val=0.99 rise=1 td=9m targ v(inv) val=2.31 rise=1 td=9m')
        limits['inv_rise']=[3.0e-7,5.2e-7]
    old,other,interfaces=legacy_bench(by,other,module_rows,deck,metric)
    if not extended:need(old and not other,'J1 · 基础模块负载不完整或存在额外负载')
    if 'sensor' in old:
        limits.update(sda_rise=[3.0e-7,5.0e-7],scl_rise=[3.0e-7,5.0e-7])
    if extended:interfaces['J3']='组合模块引脚与理想激励边界'
    return keys+old,other,interfaces,'\n'.join(deck+['.tran 2u 16m','.end','']),limits

def simulate(board,module_rows=None):
    bench=generate(board['parts'],module_rows)
    report=dict(board=board['digest'],release=False,electricalPass=False,status='NO_MODEL',
                models=[],unmodeled=[p['ref'] for p in board['parts']])
    if bench is None:
        return report
    keys,other,interfaces,circuit,bounds=bench
    report.update(models=keys,interfaceOnly=interfaces,modeled=sorted({p['ref'] for p in board['parts']}-set(other)-set(interfaces)),unmodeled=other,limits=bounds,circuit=circuit)
    return measure(report,circuit,bounds,bool(other or 'U1' in interfaces))

def measure(report,circuit,bounds,partial):
    # Internal trusted bench generators only. Never accept a submitted SPICE deck.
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
    report.update(status=('PARTIAL' if partial else 'PASS') if ok else 'BLOCKED',
        electricalPass=ok and not partial,referencePass=ok,values=values,failed=failed,exitCode=run.returncode)
    return report
