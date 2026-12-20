"""Generate project-local footprints from the same audited, unrotated pad definitions."""
import json

def write_lib(folder,d):
    pro={'meta':{'filename':'review.kicad_pro','version':1},'board':{'design_settings':{
         'drc_exclusions':[],'rules':{'min_clearance':0.2,'min_track_width':0.2,'min_copper_edge_clearance':0.3,
          'min_via_diameter':d['viaSize'],'min_through_hole_diameter':d['hole'],'min_via_annular_width':0.15},
         'rule_severities':{'missing_courtyard':'error','track_not_centered_on_via':'error'}}},
         'net_settings':{'classes':[{'name':'Default','clearance':0.2,'track_width':0.2,'via_diameter':d['viaSize'],'via_drill':d['hole']}],'meta':{'version':4}}}
    (folder/'review.kicad_pro').write_text(json.dumps(pro,indent=2))
    (folder/'fp-lib-table').write_text('(fp_lib_table (version 7) (lib (name "CostPilot")(type "KiCad")(uri "${KIPRJMOD}/CostPilot.pretty")(options "")(descr "Derived from project pad geometry")))\n')
    root=folder/'CostPilot.pretty';root.mkdir(exist_ok=True)
    for p in d['board']['parts']:
        name=p['footprint']
        lines=[f'(footprint "{name}" (version 20240108) (generator "CostPilot") (layer "F.Cu") (attr smd)',
        '(fp_text reference "REF**" (at 0 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.14))))',
        f'(fp_text value "{name}" (at 0 0) (layer "F.Fab") hide (effects (font (size 0.7 0.7) (thickness 0.12))))']
        for layer,ext in [('F.CrtYd',.25),('F.Fab',0)]:
            u,v=p['w']/2+ext,p['h']/2+ext
            lines.append(f'(fp_rect (start {-u} {-v}) (end {u} {v}) (stroke (width 0.05) (type solid)) (fill none) (layer "{layer}"))')
        for pad in p['pads']:
            shape='oval' if pad['oval'] else 'rect'
            lines.append(f'''(pad "{pad['id']}" smd {shape} (at {pad['x']} {-pad['y']}) (size {pad['w']} {pad['h']}) (layers "F.Cu" "F.Paste" "F.Mask"))''')
        (root/(name+'.kicad_mod')).write_text('\n'.join(lines+[')']))
