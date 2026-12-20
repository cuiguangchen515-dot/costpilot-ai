"""Fault injection against the actual intermediate DRC/export path."""
from copy import deepcopy
import json
import zipfile
import pytest
from app.manufacturing import build_bom, run_routing_drc, validate_fabrication, write_pcb_exports
from app.manufacturing.fabrication import generate_fabrication
from tests.test_p0_pcb_fabrication import _routed, _rc_plan
from tests.test_p0_pcb_fabrication import _component


def _plan():
    components = [
        _component("R1", "RMC06037.5K1%N", "R0603", "7.5k", "C325628"),
        _component("C1", "GRM188R72A153MAC4D", "C0603", "15nF", "C6261804"),
        _component("R2", "RMC06037.5K1%N", "R0603", "7.5k", "C325628"),
        _component("U1", "NE555", "DIP-8", "NE555", "", 8),
    ]
    for key in ("device_uuid", "symbol_uuid", "footprint_uuid"):
        components[2][key] = components[0][key]
    nets = [{"name": "N1", "pins": [{"pin": "R1.1"}, {"pin": "R2.1"}]}]
    return {"binding": {"status": "BOUND", "plan": {"components": components, "nets": nets}}}


def checks(layout):
    return {c['check_id']:c for c in run_routing_drc(layout)['checks']}


def signal(layout):
    return next(t for t in layout['routing']['traces'] if t['net']=='VOUT')


def test_bottom_trace_does_not_connect_top_pads():
    layout=_routed(); layout['routing']['pour']=None
    signal(layout)['layer']='BOTTOM'
    assert checks(layout)['CONNECTIVITY']['status']=='FAIL'


def test_same_net_segments_join():
    layout=_routed(); t=signal(layout); points=t['points']; t['points']=points[:2]
    layout['routing']['traces'].append(dict(t,id='SEG2',points=points[1:]))
    assert checks(layout)['CONNECTIVITY']['status']=='PASS'


def test_different_layer_crossing_is_not_short():
    layout=_routed(); layout['routing']['pour']=None
    t=deepcopy(signal(layout)); t.update(id='OTHER',net='VIN',layer='BOTTOM')
    layout['routing']['traces'].append(t)
    assert checks(layout)['SHORT']['status']=='PASS'
    assert checks(layout)['ORPHAN_COPPER']['status']=='FAIL'


def test_parallel_edge_overlap_is_short_not_clearance():
    layout=_routed(); layout['routing']['pour']=None
    layout['routing']['traces'] += [dict(id='A',net='VIN',layer='BOTTOM',width_mm=.5,points=[[2,2],[4,2]]),dict(id='B',net='VOUT',layer='BOTTOM',width_mm=.5,points=[[2,2.4],[4,2.4]])]
    c=checks(layout)['SHORT']; assert c['status']=='FAIL'
    assert any({i['a'],i['b']}=={'TRACE:A','TRACE:B'} for i in c['detail']['items'])


def test_finite_positive_geometry_required():
    layout=_routed(); signal(layout)['width_mm']=float('nan')
    assert checks(layout)['COPPER_INPUT']['status']=='FAIL'


def test_duplicate_trace_identity_rejected():
    layout=_routed(); layout['routing']['traces'].append(deepcopy(signal(layout)))
    assert checks(layout)['COPPER_INPUT']['status']=='FAIL'


def test_wrong_net_membership_rejected():
    layout=_routed(); next(n for n in layout['nets'] if n['name']=='VOUT')['pads'].append('R1.1')
    assert checks(layout)['COPPER_INPUT']['status']=='FAIL'


def test_unknown_geometry_without_pour_rejected():
    layout=_routed(); layout['routing']['pour']=None; layout['components'][0]['pads'][0]['layer']='BOTTOM'
    assert checks(layout)['COPPER_INPUT']['status']=='FAIL'


def test_pad_edge_clearance():
    layout=_routed(); layout['components'][0]['pads'][0]['x_mm']=.1
    assert checks(layout)['CLEARANCE']['status']=='FAIL'


def test_bad_drc_blocks_and_invalidates_bundle(tmp_path):
    good=write_pcb_exports(tmp_path,_rc_plan()); bundle=good['fabrication']['zip_path']; assert bundle.exists()
    layout=good['layout']; layout['routing']['traces'].remove(signal(layout))
    result=generate_fabrication(tmp_path,layout)
    assert result['status']=='BLOCKED' and not bundle.exists()
    assert result['manifest']['drc']['status']=='FAIL'


def test_gerber_hash_detects_valid_syntax_edit(tmp_path):
    write_pcb_exports(tmp_path,_rc_plan()); assert validate_fabrication(tmp_path)['status']=='PASS'
    path=tmp_path/'exports/gerber/top_copper.gbr'; path.write_text(path.read_text()+'G04 changed*\n')
    assert validate_fabrication(tmp_path)['status']=='FAIL'


def test_layout_digest_mismatch(tmp_path):
    write_pcb_exports(tmp_path,_rc_plan()); path=tmp_path/'exports/pcb_layout.json'
    layout=json.loads(path.read_text()); layout['source']='changed'; path.write_text(json.dumps(layout))
    assert validate_fabrication(tmp_path)['status']=='FAIL'


def test_zip_mismatch(tmp_path):
    result=write_pcb_exports(tmp_path,_rc_plan()); path=result['fabrication']['zip_path']
    with zipfile.ZipFile(path,'w') as z: z.writestr('fabrication_manifest.json','{}')
    assert validate_fabrication(tmp_path)['status']=='FAIL'


def test_bom_distinct_uuids_not_merged():
    plan=_plan(); plan['binding']['plan']['components'][2]['footprint_uuid']='different'
    assert build_bom(plan)['summary']['line_count']==4


def test_bom_duplicate_reference_rejected():
    plan=_plan(); plan['binding']['plan']['components'][2]['refdes']='R1'
    with pytest.raises(ValueError,match='duplicate BOM'): build_bom(plan)
