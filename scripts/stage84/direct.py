from design import *
from emit import run
import re,shutil,csv
b=Path(sys.argv[1])/'LDO2'
b.mkdir(parents=True,exist_ok=False)
d=read(HERE/'ldo.json')
board=d['board']
write_lib(b,d);sch(board,b)
s=(b/'review.kicad_sch').read_text().replace('S8.1 standard','S8.4 DIRECT')
g=set(re.findall(r'\(global_label "(\w+)"',s));power=''
for n in sorted(g):
 power+=f'''(symbol "Rail:{n}" (power) (pin_numbers hide) (pin_names hide) (in_bom no) (on_board no)
 (property "Reference" "#PWR" (at 0 0 0) (effects (font (size 1 1)) hide))
 (property "Value" "{n}" (at 0 1.27 0) (effects (font (size 1 1))))
 (symbol "{n}_1_1" (pin power_in line (at 0 0 0) (length 0) (name "{n}" (effects (font (size 1 1)))) (number "1" (effects (font (size 1 1)))))))'''
cnt=0
def cv(m):
 global cnt
 n,x,y,a=m.groups();cnt+=1;r=f'#PWR{cnt:03d}';side='right' if a=='180' else 'left'
 return f'''(symbol (lib_id "Rail:{n}") (at {x} {y} 0) (unit 1) (in_bom no) (on_board no) (dnp no) (uuid {uid(r)})
 (property "Reference" "{r}" (at {x} {y} 0) (effects (font (size 1 1)) hide))
 (property "Value" "{n}" (at {x} {y} 0) (effects (font (size 1 1)) (justify {side} bottom)))
 (pin "1" (uuid {uid('pp'+r)})) (instances (project "review" (path "/{uid('LDO')}" (reference "{r}") (unit 1)))))'''
s=re.sub(r'\(global_label "(\w+)" \(shape passive\) \(at (\S+) (\S+) (\d+)\) .*?\(uuid [^)]*\)\)',cv,s)
(b/'review.kicad_sch').write_text(s.replace('(lib_symbols ','(lib_symbols '+power))
(b/'Rail.kicad_sym').write_text('(kicad_symbol_lib (version 20231120) (generator "CostPilot") '+power.replace('Rail:','')+')')
(b/'sym-lib-table').write_text((b/'sym-lib-table').read_text().strip()[:-1]+' (lib (name "Rail")(type "KiCad")(uri "${KIPRJMOD}/Rail.kicad_sym")(options "")(descr "")))')
# Real input connector supplies VIN and its return. U1 pin 2 drives VOUT.
def typepins(text):
    for r,qty in [('J1',2),('U1',1)]:
        start=text.index('(symbol "LDO_'+r+'_1_1"')
        end=text.find('\n',start)
        row=text[start:end]
        if r=='J1':out=row.replace('pin passive','pin power_out')
        else:out=re.sub(r'pin passive(?= line [^"]*"OUT")','pin power_out',row)
        need(out.count('pin power_out')==qty,'POWER_SOURCES')
        text=text[:start]+out+text[end:]
    return text
for name in ('review.kicad_sch','Stage7.kicad_sym'):
    file=b/name;text=typepins(file.read_text())
    if name.endswith('_sch'):
        refs=iter(p['ref'] for p in board['parts'])
        text=re.sub(r'\(property "Name" "[^"]+"',lambda m:'(property "Name" "Stage7_LDO_'+next(refs)+'"',text)
    file.write_text(text)
pcb=kicad(d)
for part in board['parts']:
    ref=part['ref'];k='(attr smd)\n(fp_text reference "'+ref+'"'
    need(pcb.count(k)==1,'LINK')
    fields=''.join(f'(property "{field}" "{v}" (at 0 0 0) (layer "F.Fab") hide (effects (font (size 0.8 0.8) (thickness 0.14))))' for field,v in [('Name','Stage7_LDO_'+ref),('Nominal',part['value']),('Supplier',part['supplier'])])
    pcb=pcb.replace(k,f'(path "/{uid("LDO_"+ref)}") '+fields+k)
(b/'review.kicad_pcb').write_text(pcb)
save(b/'routes.json',d)
with (b/'BOM.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f);w.writerow(['Ref','Value','Part','Footprint','Binding'])
    for a in board['parts']:w.writerow([a['ref'],a['value'],a['mpn'],a['footprint'],a['supplier']])
need(cnt==12 and 'global_label' not in (b/'review.kicad_sch').read_text(),'RAILS')
run(b)
