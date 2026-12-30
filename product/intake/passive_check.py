"""Generate a passive two-channel test bench from audited pad connectivity."""
import math, os, re, shutil, subprocess, tempfile
from pathlib import Path

def model(board, gain_b):
    parts={a['ref']:a for a in board['parts']}
    if set(parts)!=set('J1 J2 R1 R2 R3 R4 C1 C2'.split()) or len(board['parts'])!=8:
        return None
    def nets(ref):
        return [v for k,v in sorted(parts[ref]['map'].items(),key=lambda x:int(x[0]))]
    i,o=nets('J1'),nets('J2')
    if len(i)!=4 or len(o)!=4 or i[1]!=i[3] or o[1]!=o[3] or o[1]!=i[1] or len(set(i+o))!=5 or '' in i+o:
        return None
    def value(ref):
        s=parts[ref]['value']
        m=re.fullmatch(r'([0-9]+(?:\.[0-9]+)?)(k|R|n|u|p|M)?',s)
        if not m: raise ValueError('unsupported component value')
        unit=m[2] or ''
        if (unit not in ('k','R','M','') if ref.startswith('R') else unit not in ('n','u','p')):
            raise ValueError('wrong unit')
        v=float(m[1])*{'':1,'k':1e3,'R':1,'M':1e6,'u':1e-6,'n':1e-9,'p':1e-12}[unit]
        if not 0<v<1e10:raise ValueError('value outside model')
        return v
    lines=['CostPilot - ideal unloaded passive input test, 3.3 V + 10 mV at 1 kHz']
    measures={}; analytic={}
    for j,ch in enumerate('ab'):
        top,low,cap='R'+str(2*j+1),'R'+str(2*j+2),'C'+str(j+1)
        for ref,want in [(top,[i[2*j],o[2*j]]),(low,[o[2*j],i[1]]),(cap,[o[2*j],i[1]])]:
            if sorted(nets(ref))!=sorted(want):return None
        a,b,c=map(value,(top,low,cap))
        lines += [f'V{ch} in{ch} 0 SIN(3.3 0.01 1k)',f'{top} in{ch} out{ch} {a:.12g}',
                  f'{low} out{ch} 0 {b:.12g}',f'{cap} out{ch} 0 {c:.12g}']
        gain=b/(a+b)
        ref_gain=0.5 if not j else gain_b
        for name,expr,op,expected,lo,hi in [
                ('out','v(out'+ch+')','avg',3.3*gain,3.3*ref_gain-.04,3.3*ref_gain+.04),
                ('current','i(v'+ch+')','avg',-3.3/(a+b),-.0008,-.00025),
                ('ripple','v(out'+ch+')','pp',.02*gain/math.hypot(1,2*math.pi*1000*a*gain*c),
                 .005 if ref_gain<.6 else .016,.0065 if ref_gain<.6 else .020)]:
            k=name+ch
            measures[k]=[lo,hi]
            lines.append(f'.meas tran {k} {op} {expr} from=4m to=8m')
            analytic[k]=expected
    return '\n'.join(lines+['.tran 2u 8m','.end','']),measures,analytic

def executable():
    # Same supported local tool location as backend/app/spice/runner.py.
    configured=os.environ.get('NGSPICE_BIN')
    if configured:
        path=Path(configured)
        return str(path) if path.is_absolute() and path.is_file() else None
    for name in ('ngspice_con','ngspice'):
        path=shutil.which(name)
        if path and Path(path).is_absolute():return path
    local=Path.home()/'.costpilot-tools'/'ngspice-env'/'Library'/'bin'/'ngspice_con.exe'
    return str(local) if local.is_file() else None

def check(board,gain_b):
    result=dict(status='NO_MODEL',electricalPass=False,release=False,board=board['digest'])
    try: bench=model(board,gain_b)
    except ValueError:bench=None
    if not bench:return result,'',''
    circuit,bounds,calc=bench
    def bad(vals):
        return [k for k,(lo,hi) in bounds.items() if k not in vals or not lo<=vals[k]<=hi]
    result.update(limits=bounds,analytic=calc,analyticFailures=bad(calc))
    exe=executable()
    if not exe:
        result.update(status='NOT_INSTALLED')
        return result,circuit,''
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp,'test.cir').write_text(circuit,encoding='ascii')
        try:
            run=subprocess.run([exe,'-n','-b','test.cir'],cwd=tmp,stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT,timeout=30,
                               creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except (OSError,subprocess.TimeoutExpired) as err:
            result.update(status='ENGINE_ERROR')
            return result,circuit,type(err).__name__
    log=run.stdout.decode('utf8','replace')
    vals={}
    for k in bounds:
        m=re.search(r'(?mi)^\s*'+k+r'\s*=\s*([-+0-9.eE]+)',log)
        if m:vals[k]=float(m[1])
    failed=bad(vals)
    ok=run.returncode==0 and not failed and not bad(calc) and not re.search(r'(?im)^\s*(?:fatal|error|warning:.*failed)',log)
    result.update(status='PASS' if ok else 'BLOCKED',electricalPass=ok,values=vals,failed=failed,exitCode=run.returncode)
    return result,circuit,log
