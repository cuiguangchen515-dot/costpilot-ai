import pytest
from app.stage2_close.ldo import REQUEST, TEST_BOUNDS, plan


def test_two_regulators_and_cap_selection():
    a = plan('LDO 双层板，输入 5V，输出 3.3V，负载 50mA', dict(TEST_BOUNDS, vin_min=4.8))
    b = plan('5V 输入，固定 1.8V 输出，负载 0.05A，LDO 双层板', TEST_BOUNDS)
    assert [x['supplier'] for x in a['parts']] == ['C6186','C15850','C45783']
    assert [x['supplier'] for x in b['parts']] == ['C80105','C28323','C15850']
    assert a['capacitor_targets_uF']=={'input':10,'output':22}
    assert b['capacitor_targets_uF']=={'input':1,'output':10}
    assert a['nominal_loss_mW']==85 and b['nominal_loss_mW']==160
    assert a['nets']==b['nets'] and a['design_id']!=b['design_id']


@pytest.mark.parametrize('ma',[5,10,20,25,40,50])
def test_loss(ma):
    p=plan(REQUEST.replace('50mA',str(ma)+'mA'),TEST_BOUNDS)
    assert p['nominal_loss_mW']==pytest.approx(3.2*ma)
    assert p['high_line_loss_mW']==pytest.approx(3.45*ma)


@pytest.mark.parametrize('change',['2.5V','1.2V','3.0V','5V'])
def test_unsupported_output(change):
    with pytest.raises(ValueError):plan(REQUEST.replace('1.8V',change),TEST_BOUNDS)


@pytest.mark.parametrize('text',[REQUEST+'，输出 3.3V',REQUEST+'，温度 80℃',
    REQUEST.replace('50mA','0mA'),REQUEST.replace('50mA','5 0mA'),REQUEST.replace('5V','-5V'),
    REQUEST.replace('LDO','Buck'),REQUEST.replace('负载',''),REQUEST.replace('50mA','51mA')])
def test_reject_unrepresented_requirements(text):
    with pytest.raises(ValueError):plan(text,TEST_BOUNDS)
