from copy import deepcopy
import pytest
from app.engines.schematic.planner import LIB, compile_book, reflow
from app.engines.schematic.comparison import parts_list,compare
from app.engines.schematic.sheet import sheet_layout

TEXTS=[LIB[k]['request'] for k in ('3V3','1V8','555')]


def test_shared_bom_and_spacing():
    a=compile_book(TEXTS)['project']['metadata']
    b=reflow(TEXTS,True)['project']['metadata']
    assert a['bom']==b['bom'] and a['layoutComparison']==b['layoutComparison']
    items={r['supplier']:r for r in a['bom']}
    assert len(items)==11 and sum(r['quantity'] for r in items.values())==13
    assert items['C15850']['refs']==['P1.C1','P2.C2']
    assert items['C23231']['refs']==['P3.R1','P3.R2']


def test_repeated_modules_and_identity():
    book=compile_book([TEXTS[2]]*8)
    data=book['project']['metadata']
    assert len(data['layoutComparison'])==8
    assert len(data['pins'])==160
    assert sum(r['quantity'] for r in data['bom'])==56
    assert len(set(v for r in data['bom'] for v in r['refs']))==56
    assert book['pages'][0]['lines'] is not book['pages'][1]['lines']


@pytest.mark.parametrize('key,lengths,turns',[('3V3',(915,1230),7),('1V8',(585,675),4),('555',(1520,1880),14)])
def test_scoring(key,lengths,turns):
    a,b=sheet_layout(key),sheet_layout(key,False)
    data=compare(a,b)
    assert [d['wireLength'] for d in data.values()]==list(lengths)
    assert all(d['pathTurns']==turns and d['titleClearance']>=20 for d in data.values())
    assert data['wide']['lengthScore']==round(100*lengths[0]/lengths[1],1)
    assert data['compact']['lengthScore']==100
    assert compare(a,a)['wide']['lengthScore']==100


def test_reject_wrong_product():
    a=sheet_layout('3V3')
    b=deepcopy(a)
    b['parts'][0]['mpn']='wrong'
    with pytest.raises(ValueError,match='conflicting'):parts_list([a,b])
    with pytest.raises(ValueError,match='unequal'):compare(a,b)
    with pytest.raises(ValueError,match='unequal'):compare(a,sheet_layout('1V8'))


def test_reject_duplicate_reference():
    a=sheet_layout('3V3')
    a['parts'].append(a['parts'][0])
    with pytest.raises(ValueError,match='duplicate'):parts_list([a])
