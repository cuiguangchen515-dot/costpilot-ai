"""Logical composition and malformed-input checks. No EDA writes."""
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.engines.schematic.composition import compose
from app.engines.schematic.planner import LIB, compile_book, reflow

TEXTS = [LIB[k]['request'] for k in ('3V3', '1V8', '555')]


@pytest.fixture(scope='module')
def project():
    return compile_book(TEXTS)['project']


def test_default_isolation(project):
    c = project['metadata']['composition']
    assert c['sharedPages']==[] and len(c['nets'])==13 and c['pinCount']==36
    assert all(not g['shared'] and len(g['endpoints'])==1 for g in c['nets'])


@pytest.mark.parametrize('pages', [[],[1,2],[1,3],[2,3],[1,2,3]])
def test_all_variants(project,pages):
    before = deepcopy(project)
    c = compose(project,pages)
    assert c == compose(project,pages[::-1])
    assert before == project
    assert len(c['nets'])==13-2*max(0,len(pages)-1)
    assert len({g['id'] for g in c['nets']})==len(c['nets'])
    pins=[p for g in c['nets'] for p in g['pins']]
    assert len(pins)==len({p['ref'] for p in pins})==36
    assert {p['id'] for p in pins}==set(project['metadata']['pins'])
    shared={g['name']:g for g in c['nets'] if g['shared']}
    assert set(shared)==({'EXT_5V','COMMON_GND'} if pages else set())
    for group in shared.values():
        assert [m['page'] for m in group['endpoints']]==pages
        assert {p['page'] for p in group['pins']}==set(pages)
    assert {g['name'] for g in c['nets']} >= {'P1.VOUT','P2.VOUT','P3.N_TRIG','P3.N_OUT'}
    if pages==[1,2,3]:
        assert {p['ref'] for p in shared['EXT_5V']['pins']} == {
            'P1.U1.3','P1.C1.1','P2.U1.3','P2.C1.1','P3.U1.4','P3.U1.8','P3.R1.1'}
        assert len(shared['COMMON_GND']['pins'])==10


def test_identity_and_price_preserved(project):
    all_pages=[1,2,3]
    wide=reflow(TEXTS,True,all_pages)['project']
    assert wide['metadata']['composition']==compose(project,all_pages)
    assert wide['metadata']['composition']['id']!=compose(project,[])['id']
    assert wide['metadata']['bom']==project['metadata']['bom']
    assert wide['id']==project['id']
    assert wide['metadata']['pages']!=project['metadata']['pages']


def test_repeated_555():
    c=compile_book([TEXTS[2]]*8,shared_pages=list(range(1,9)))['project']['metadata']['composition']
    assert len(c['nets'])==42 and c['pinCount']==160
    assert len([g for g in c['nets'] if g['name'].endswith('.N_TRIG')])==8


@pytest.mark.parametrize('issue',['cross_pin','extra_pin','orphan','net_id','identity','role','wrong_sheet'])
def test_fail_closed(project,issue):
    p=deepcopy(project)
    a,b,_=p['schematics']
    pins=p['metadata']['pins']
    if issue=='cross_pin':a['nets'][0]['pin_ids'][0]=b['nets'][0]['pin_ids'][0]
    if issue=='extra_pin':pins['extra']=next(iter(pins.values()))
    if issue=='orphan':a['nets'][0]['pin_ids'].pop()
    if issue=='net_id':a['nets'][0]['id']=b['nets'][0]['id']
    if issue=='identity':a['components'][0]['supplier_part']='other'
    if issue=='role':p['metadata']['pages'][a['id']]['nets']['U1.3']='VOUT'
    if issue=='wrong_sheet':a['nets'][0]['schematic_id']=b['id']
    with pytest.raises(ValueError):compose(p,[1,2,3])


@pytest.mark.parametrize('payload',[{'shared_pages':v} for v in ([1],[1,1],[1,4],[0,2],[True,2],['1',2],[-1,1],[1.0,2],None)]+[
    {'connections':[['P1.VOUT','P2.VOUT']]}, {'shared_pages':[1,2],'shared_voltage':12}])
def test_reject_unknown_connections(payload):
    assert TestClient(app).post('/api/schematic/preview',json=dict(requests=TEXTS,**payload)).status_code==422


def test_api():
    client=TestClient(app)
    response=client.post('/api/schematic/preview',json=dict(requests=TEXTS,shared_pages=[3,1],optimize=True))
    assert response.status_code==200
    assert response.json()['project']['metadata']['composition']['sharedPages']==[1,3]
