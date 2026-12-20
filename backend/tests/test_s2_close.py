import pytest
from app.stage2_close.ldo import REQUEST, TEST_BOUNDS, confirm_inventory, plan

def test_isolated():
    b=plan(REQUEST,TEST_BOUNDS)
    assert b['design_id']!=plan(REQUEST,TEST_BOUNDS)['design_id']
    assert b['scope']=='CANDIDATE_ONLY' and b['ir']['status']['overall_status']=='NEEDS_INPUT'
    assert (b['nominal_loss_mW'],b['high_line_loss_mW'])==(160,172.5)
    assert [p['supplier'] for p in b['parts']]==['C80105','C28323','C15850']

@pytest.mark.parametrize('bounds',[{},dict(vin_min=5.01),dict(vin_max=6),dict(layers=4),dict(ambient_c=float('nan'))])
def test_bad_envelope(bounds):
    with pytest.raises(ValueError): plan(REQUEST,TEST_BOUNDS|bounds if bounds else {})

@pytest.mark.parametrize('old,new',[('1.8','3.3'),('50mA','100mA'),('双层','四层'),('5V','12V')])
def test_no_fallback(old,new):
    with pytest.raises(ValueError): plan(REQUEST.replace(old,new),TEST_BOUNDS)

def test_pin_inventory():
    b=plan(REQUEST,TEST_BOUNDS)
    pins='C1.1 C1.2 C2.1 C2.2 U1.1 U1.2 U1.3 U1.4'.split()
    assert confirm_inventory(b,pins)['nets']['VOUT']==['C2.2','U1.2','U1.4']
    for bad in (pins[:-1],pins+['U1.4'],pins+['U1.5']):
        with pytest.raises(ValueError):confirm_inventory(b,bad)
