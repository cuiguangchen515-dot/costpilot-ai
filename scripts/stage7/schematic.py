"""Generate an editable sheet, project symbols and named nets from the same new IR."""
from uuid import uuid5,NAMESPACE_URL
from pathlib import Path
def uid(s):return str(uuid5(NAMESPACE_URL,'urn:costpilot:s7:'+s))
def sch(b,path):
    rev='S8.1 '+b['policy'] if 'policy' in b else 'S7.2'
    name=b['name'];sheet=uid(name)
    custom=b.get('sheet')
    if custom:rev='S8.4'
    def fmt(x):return str(round(x,4))
    def xy(x,y):return fmt(x)+' '+fmt(y)
    def font(size=1.27):return f'(font (size {size} {size}))'
    def prop(key,value,x,y,hide=False):
        return f'(property "{key}" "{value}" (at {xy(x,y)} 0) (effects {font()} {"hide" if hide else ""}))'
    def line(points):
        pts=' '.join('(xy '+xy(x,y)+')' for x,y in points)
        return f'(polyline (pts {pts}) (stroke (width 0.254) (type default)) (fill (type none)))'
    def rect(w,h):
        return f'(rectangle (start {xy(-w,h)}) (end {xy(w,-h)}) (stroke (width 0.254) (type default)) (fill (type background)))'
    libs=[];devices=[];wires=[];free=iter([(86.36,58.42),(180.34,58.42),(86.36,118.11),(180.34,118.11),(132.08,151.13),(132.08,34.29)])
    def caption(s,x,y,size):
        return f'(text "{s}" (exclude_from_sim no) (at {xy(x,y)} 0) (effects {font(size)} (justify left bottom)) (uuid {uid(name+s)}))'
    devices.append(caption('COSTPILOT    /    '+(rev if 'policy' in b or custom else 'S07')+'    /    '+name,20.32,19.05,3))
    devices.append(caption('ENGINEERING REVIEW     |     NOMINAL ONLY',20.32,26.67,1.52))
    if custom:
        bands={'BUS':[(31,'01     I2C   /   temperature, memory and digital expansion')],
               'ADC':[(115,'01     SPI   /   10-bit converter and reference'),(216,'02     Analog inputs   /   1k and 10n low-pass filters')],
               'NODE':[(31,'01     I2C   /   temperature, memory and digital expansion'),(115,'02     Programming and control'),(115,'03     SPI acquisition'),(216,'04     Analog inputs   /   1k and 10n low-pass filters')]}
        for y,title in bands[name]:
            devices.append(caption(title,226 if title.startswith('03') else 20.32,y,1.78))
    for p in b['parts']:
        r=p['ref'];category=r[0];key=name+'_'+r;uuid=uid(key)
        fp='CostPilot:'+p['footprint'];value=p['mpn']
        if custom:x,y=[round(c/1.27)*1.27 for c in custom[r]]
        elif category=='J':x,y=(34.29 if r=='J1' else 242.57),88.9
        elif r=='TVS1':x,y=48.26,139.7
        elif category in 'UD':x,y=133.35,88.9
        else:x,y=next(free)
        pins=[];elems=[];count=len(p['pads'])
        if r=='TVS1':
            w=5.08;h=2.54;span=8.89;layout=[(-1,0),(1,0)]
            for m in [-1,1]:
                elems.append(line([(m*3,1.8),(m*3,-1.8),(0,0),(m*3,1.8)]))
                elems.append(line([(m*3,0),(m*w,0)]))
            elems.append(line([(-.75,1.25),(0,1.8),(0,-1.8),(.75,-1.25)]))
        elif category in 'RCD':
            w=3.81;h=2.54;span=7.62
            if category=='R':elems.append(rect(w,1.27))
            if category=='C':
                for sign in [-1,1]:
                    elems.extend([line([(sign*.635,2.54),(sign*.635,-2.54)]),line([(sign*.635,0),(sign*w,0)])])
            if category=='D':
                elems.extend([line([(2.54,2.54),(2.54,-2.54),(-2.54,0),(2.54,2.54)]),line([(-2.54,2.54),(-2.54,-2.54)]),line([(-w,0),(-2.54,0)]),line([(w,0),(2.54,0)])])
                for t in [0,1.9]:elems.append(line([(t,3),(t-2,5),(t-1,5)]))
                h=5.08
            layout=[(-1,0),(1,0)]
        else:
            w=11.43;span=15.24
            split=(count+1)//2
            if category=='J':
                layout=[(1 if r=='J1' else -1,(count-1-2*i)*2.54) for i in range(count)]
            else:
                layout=[(-1,(split-1-2*i)*2.54) for i in range(split)]+[(1,(2*i-(count-split-1))*2.54) for i in range(count-split)]
            h=max(abs(a[1]) for a in layout)+2.54
            elems.append(rect(w,h))
        for pad,(side,dy) in zip(p['pads'],layout):
            pin=pad['id'];net=pad['net']
            pn=pad['name'] if category!='J' else 'P'+pin
            role=pad.get('role','passive')
            pins.append(f'(pin {role} line (at {xy(side*span,dy)} {0 if side<0 else 180}) (length 3.81) (name "{pn}" (effects {font(1.016)})) (number "{pin}" (effects {font(1.016)})))')
            a=xy(x+side*span,y-dy);z=xy(x+side*(span+6.35),y-dy)
            wires.append(f'(wire (pts (xy {a}) (xy {z})) (stroke (width 0) (type default)) (uuid {uid(key+"wire"+pin)}))')
            if custom:
                wires.append(f'(label "{net}" (at {z} {180 if side<0 else 0}) (effects {font(1.2)} (justify {"right" if side<0 else "left"} bottom)) (uuid {uid(key+"net"+pin)}))')
            else:wires.append(f'(global_label "{net}" (shape passive) (at {z} {180 if side<0 else 0}) (effects {font(1.27)} (justify {"right" if side<0 else "left"} bottom)) (uuid {uid(key+"net"+pin)}))')
        pinStyle='(pin_numbers hide) (pin_names hide)' if category in 'RCD' or r=='TVS1' else '(pin_names (offset 0.8))'
        sym=f'''(symbol "Stage7:{key}" {pinStyle} (in_bom yes) (on_board yes)
          {prop('Reference',category,0,h+2.54)} {prop('Value',value,0,-h-2.54)} {prop('Footprint',fp,0,0,True)}
          (symbol "{key}_0_1" {" ".join(elems)}) (symbol "{key}_1_1" {" ".join(pins)}))'''
        libs.append(sym)
        refs=' '.join(f'(pin "{k+1}" (uuid {uid(key+"pin"+str(k))}))' for k in range(count))
        devices.append(f'''(symbol (lib_id "Stage7:{key}") (at {xy(x,y)} 0) (unit 1) (in_bom yes) (on_board yes) (dnp {"yes" if p.get("dnp") else "no"}) (uuid {uuid})
          {prop('Reference',r,x,y-h-2.54)} {prop('Value',value,x,y+h+2.54)} {prop('Footprint',fp,x,y,True)}
          {prop('Name',('Stage7_'+key) if custom else value,x,y,True)} {prop('Nominal',p['value'],x,y+h+5.08,category not in 'RC')} {prop('Supplier',p['supplier'],x,y,True)}
          {refs} (instances (project "review" (path "/{sheet}" (reference "{r}") (unit 1)))))''')
    library='\n'.join(libs)
    (path/'Stage7.kicad_sym').write_text('(kicad_symbol_lib (version 20231120) (generator "CostPilot") '+library.replace('"Stage7:','"')+')')
    (path/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "Stage7")(type "KiCad")(uri "${KIPRJMOD}/Stage7.kicad_sym")(options "")(descr "Stage 7 planning symbols")))')
    (path/'review.kicad_sch').write_text(f'''(kicad_sch (version 20231120) (generator "CostPilot") (uuid {sheet}) (paper "{'A3' if custom else 'A4'}")
        (title_block (title "CostPilot {name} / {rev if "policy" in b or custom else "S7"}") (rev "{rev}") (company "SOFTWARE REVIEW"))
        (lib_symbols {library}) {" ".join(wires)} {" ".join(devices)}
        (sheet_instances (path "/" (page "1"))))''')
