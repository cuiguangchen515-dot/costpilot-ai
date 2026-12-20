from copy import deepcopy
from json import loads
from app.engines.schematic.alternates import CATALOG, screening, screen
from app.engines.schematic.planner import LIB,compile_book,reflow


def test_real_catalog_match_and_no_substitution():
    requests=[LIB[k]['request'] for k in ['3V3','1V8','555']]
    m=compile_book(requests)['project']['metadata']
    assert len(m['bom'])==11 and len(m['screening']['matched'])==5
    pairs=[(r['supplier'],v) for r in m['screening']['matched'] for v in r['candidates']]
    assert len(pairs)==1
    sku,v=pairs[0]
    assert sku=='C15850' and v['supplier']=='C2980800'
    assert v['status']=='BLOCKED'
    assert '符号引脚编号或几何不同' in v['reasons']
    assert '厂商信息不全' in v['reasons']
    assert not any(r['supplier']==v['supplier'] for r in m['bom'])
    assert reflow(requests,True)['project']['metadata']['screening']==m['screening']


def test_missing_base_and_duplicate_base_do_not_make_claims():
    part=loads(CATALOG.read_text())['devices'][0]
    bom=[dict(mpn=part['manufacturer_part'],supplier=part['supplier_part'])]
    for rows in ([],[part,part]):
        assert not screening(bom,dict(captured_at='test',devices=rows))['matched']


def test_equivalent_geometry_is_not_automatic_authorization():
    a=loads(CATALOG.read_text())['devices'][0]
    b=deepcopy(a)
    b['supplier_part']='synthetic'
    b['pins'].reverse()
    b['pads'].reverse()
    assert screen(a,b)['status']=='REVIEW_ONLY'
    b['pads'][0]['width']+=1
    assert screen(a,b)['status']=='BLOCKED'
    del b['pins'][0]['x']
    assert '符号引脚资料不完整' in screen(a,b)['reasons']


def test_different_mpn_ignored_even_with_identical_geometry():
    a=loads(CATALOG.read_text())['devices'][0]
    bom=[dict(mpn=a['manufacturer_part'],supplier=a['supplier_part'])]
    other=dict(a,supplier_part='synthetic',manufacturer_part='different')
    assert not screening(bom,dict(captured_at='test',devices=[a,other]))['matched'][0]['candidates']
