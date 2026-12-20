import copy
import pytest
from app.design.quality.net_contract import compile_contract, compare, compare_closed_loop, ContractError
from app.design.quality.schematic_wiring import plan_wiring
from app.design.quality.pcb_style import review_pcb_style

PINS=['U1.IN','U1.OUT','U1.GND','C1.1','C1.2','C2.1','C2.2','J1.1','J1.2','J2.1','J2.2','U1.NC']
PLAN={'nets':[{'name':'VIN','pins':[{'pin':p} for p in ['U1.IN','C1.1','J1.1']]},{'name':'VOUT','pins':[{'pin':p} for p in ['U1.OUT','C2.1','J2.1']]},{'name':'GND','pins':[{'pin':p} for p in ['U1.GND','C1.2','C2.2','J1.2','J2.2']]}],'no_connect':[{'pin':'U1.NC'}]}

def snapshot(c):
    return {'pins':[{'pin':p,'net':n} for p,n in c['pin_to_net'].items()],'nc_markers':['U1.NC'],'evidence_ref':'fixture/native_readback.json'}

def test_contract_complete():
    c=compile_contract(PLAN,PINS);assert len(c['pin_to_net'])==12;assert len(c['nets']['GND'])==5

@pytest.mark.parametrize('missing',['U1.GND','C1.2','C2.2','C2.1'])
def test_missing_expected_pin(missing):
    plan=copy.deepcopy(PLAN)
    for n in plan['nets']:n['pins']=[p for p in n['pins'] if p['pin']!=missing]
    with pytest.raises(ContractError,match='unassigned'):compile_contract(plan,PINS)

@pytest.mark.parametrize('field,value',[('GND',None),('VOUT','VIN')])
def test_native_wrong_connection(field,value):
    c=compile_contract(PLAN,PINS);s=snapshot(c);p=next(x for x in s['pins'] if x['net']==field);p['net']=value
    assert compare(c,s,schematic=True)['status']=='FAIL'

def test_duplicate_pin():
    c=compile_contract(PLAN,PINS);s=snapshot(c);s['pins'].append(s['pins'][0]);assert compare(c,s)['status']=='FAIL'

def test_missing_observed_pin():
    c=compile_contract(PLAN,PINS);s=snapshot(c);s['pins'].pop();assert compare(c,s)['status']=='FAIL'

def test_absent_evidence():
    assert compare(compile_contract(PLAN,PINS),{'pins':[]})['status']=='UNKNOWN'

def test_nc_marker():
    c=compile_contract(PLAN,PINS);s=snapshot(c);s['nc_markers']=[];assert compare(c,s,schematic=True)['status']=='FAIL'

def test_nc_marker_missing_is_unknown():
    c=compile_contract(PLAN,PINS);s=snapshot(c);del s['nc_markers'];assert compare(c,s,schematic=True)['status']=='UNKNOWN'

def test_reopen_change():
    c=compile_contract(PLAN,PINS);s=snapshot(c);r=copy.deepcopy(s);r['pins'][0]['net']='WRONG';assert compare_closed_loop(c,s,s,r,s)['status']=='FAIL'

def test_closed_loop():
    c=compile_contract(PLAN,PINS);s=snapshot(c);assert compare_closed_loop(c,s,s,s,s)['status']=='PASS';assert compare_closed_loop(c,s,s,None,s)['status']=='UNKNOWN'

SIMPLE={'nets':[{'name':'N','pins':['R1.1','R2.1','R3.1']}],'no_connect':['R1.2']}
POS={'R1.1':(10,10),'R2.1':(90,10),'R3.1':(50,90),'R1.2':(10,30)}
BODY=[(35,5,65,20)]

def wire(**kwargs):
    return plan_wiring(SIMPLE,POS,BODY,(0,0,100,100),clearance=2,geometry_evidence='fixture',body_inventory_complete=True,**kwargs)

def test_wire_routes_and_junctions():
    result=wire();assert result['status']=='PLAN_READY',result
    edges=result['routes'][0]['paths'];assert all(a[0]==b[0] or a[1]==b[1] for a,b in edges);assert result['nc_markers_required']==['R1.2']

def test_wire_blocked_without_geometry():
    assert plan_wiring(SIMPLE,POS,BODY,(0,0,100,100),clearance=2,geometry_evidence=None)['status']=='BLOCKED'

def test_wire_budget():assert wire(max_nodes=1)['status']=='BLOCKED'

def test_wire_foreign_pin_keepout():
    result=wire(); assert result['status']=='PLAN_READY'
    for a,b in result['routes'][0]['paths']:
        assert not (a[0]==b[0]==10 and min(a[1],b[1])<=30<=max(a[1],b[1]))

def test_wire_singleton_blocked():
    p={'nets':[{'name':'A','pins':['R1.1']}],'no_connect':['R1.2']}
    assert plan_wiring(p,{'R1.1':(10,10),'R1.2':(20,20)},BODY,(0,0,100,100),clearance=2,geometry_evidence='fixture',body_inventory_complete=True)['status']=='BLOCKED'

def style(points,rot=90):
    return review_pcb_style([{'id':'T1','kind':'polyline','points_mm':points}],[{'refdes':'U1','rotation_deg':rot}])

def test_pcb_45():assert style([(0,0),(1,0),(2,1),(2,2)])['status']=='PASS'
@pytest.mark.parametrize('points',[[(0,0),(1,0),(1,1)],[(0,0),(1,0),(0,0)],[(0,0),(1,.3)]])
def test_pcb_bad_angle(points):assert style(points)['status']=='FAIL'

def test_pcb_rotation():assert style([(0,0),(1,0)],rot=17)['status']=='FAIL'

def test_pcb_unsupported_geometry():assert review_pcb_style([{'kind':'arc'}],[{'refdes':'R1','rotation_deg':0}])['status']=='UNKNOWN'

def test_pcb_empty_tracks_unknown():
    assert review_pcb_style([], [{'refdes':'R1','rotation_deg':0}])['status']=='UNKNOWN'

def test_search_budget():assert wire(max_searches=1)['status']=='BLOCKED'

def test_two_nets_separate():
    p={'nets':[{'name':'A','pins':['R1.1','R2.1']},{'name':'B','pins':['R3.1','R4.1']}]}
    pos={'R1.1':(10,15),'R2.1':(90,15),'R3.1':(10,85),'R4.1':(90,85)}
    res=plan_wiring(p,pos,[(40,40,60,60)],(0,0,100,100),clearance=2,geometry_evidence='fixture',body_inventory_complete=True)
    assert res['status']=='PLAN_READY';assert len(res['routes'])==2
    assert all(a[1]==b[1] for r in res['routes'] for a,b in r['paths'])
