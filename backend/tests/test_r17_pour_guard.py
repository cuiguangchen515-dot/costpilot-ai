from copy import deepcopy
from app.manufacturing.pour_guard import inspect_rectangular_pour
from app.manufacturing.routing import run_routing_drc, _seg_seg_distance, _seg_rect_distance
from app.manufacturing.fabrication import generate_fabrication
from tests.test_p0_pcb_fabrication import _routed


def test_baseline():
    layout = _routed()
    assert not inspect_rectangular_pour(layout)
    assert run_routing_drc(layout)['status'] == 'PASS'


def test_collinear_separated_segments():
    assert _seg_seg_distance((0,0,1,0),(2,0,3,0)) == 1


def test_true_segment_rectangle_distance():
    assert _seg_rect_distance((0,0,1,1),dict(x1=2,y1=0,x2=3,y2=0.5)) > 1


def test_outside_board_blocks_export(tmp_path):
    layout = _routed()
    layout['routing']['pour']['polygon'][0][0] = -0.1
    layout['routing']['pour']['polygon'][3][0] = -0.1
    layout['routing']['pour']['polygon'][-1][0] = -0.1
    assert any(x['kind']=='BOARD_EDGE' for x in inspect_rectangular_pour(layout))
    assert run_routing_drc(layout)['status']=='FAIL'
    assert generate_fabrication(tmp_path,layout)['status']=='BLOCKED'
    assert not list(tmp_path.rglob('*.gbr'))


def test_vin_through_via_short():
    layout = _routed()
    via = deepcopy(layout['routing']['vias'][0]); via.update(id='VIN_TEST',net='VIN')
    layout['routing']['vias'].append(via)
    assert any(x['kind']=='SHORT' and x['object']=='VIN_TEST' for x in inspect_rectangular_pour(layout))


def test_bottom_signal_trace_short():
    layout = _routed()
    layout['routing']['traces'].append(dict(id='VIN_TEST',net='VIN',layer='BOTTOM',width_mm=.3,points=[[2,2],[3,3]]))
    assert any(x['kind']=='SHORT' and x['object']=='VIN_TEST' for x in inspect_rectangular_pour(layout))


def test_unsupported_pads_fail_closed():
    layout = _routed(); layout['components'][0]['pads'][0]['layer']='MULTI'
    assert any(x['kind']=='UNSUPPORTED_PADSTACK' for x in inspect_rectangular_pour(layout))


def test_unsupported_shape():
    layout = _routed(); layout['routing']['pour']['polygon'][1][1] += .1
    assert any(x['kind']=='UNSUPPORTED_GEOMETRY' for x in inspect_rectangular_pour(layout))
