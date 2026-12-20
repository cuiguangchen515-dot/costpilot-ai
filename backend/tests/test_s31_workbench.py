"""Offline geometry, page, net contract and public API tests."""
from copy import deepcopy
import json
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.engines.schematic.planner import LIB,layout,compile_book,reflow,resolve,recognize,audit
from app.models.project import Project

CASES=['3V3','1V8','555']
TEXTS=[LIB[k]['request'] for k in CASES]


@pytest.mark.parametrize('key',CASES)
@pytest.mark.parametrize('compact',[True,False])
def test_connectivity(key,compact):
    plan=layout(key,compact)
    assert resolve(LIB[key]['request'])==key
    assert len(plan['parts'])==(7 if key=='555' else 3)
    assert plan['checks']['matched']==(20 if key=='555' else 8)
    assert audit(json.loads(json.dumps(plan)))==plan['checks']
    assert all(v[0]!=v[1] for v in (line['path'] for line in plan['lines']))
    assert len(set(plan['pins'].values()))==len(plan['pins'])
    for pin,pos in plan['pins'].items():
        assert any(pos in l['path'] and l['net']==plan['nets'][pin] for l in plan['lines'])


@pytest.mark.parametrize('key',CASES)
@pytest.mark.parametrize('problem',['open','point','extra','net','port','inventory','cross'])
def test_reject(key,problem):
    p=deepcopy(layout(key))
    with pytest.raises(ValueError):
        if problem=='open':p['lines'].pop()
        if problem=='point':p['lines'][0]['path'][0]=p['lines'][0]['path'][1]
        if problem=='extra':p['lines'].append(p['lines'][0])
        if problem=='net':p['nets']['U1.1']='untrusted'
        if problem=='port':p['ports'].pop()
        if problem=='inventory':
            parts=deepcopy(LIB[key]['parts'])
            parts['C1']['supplier']='other'
            recognize(parts,p['nets'])
        if problem=='cross':
            x,y=p['lines'][0]['path'][0]
            p['lines'].append(dict(net='OTHER',path=[(x,y-15),(x,y+15)]))
        audit(p)


def test_isolation_and_undo():
    raw=compile_book(TEXTS)
    result=reflow(TEXTS,True)
    a=Project.model_validate(raw['project'])
    b=Project.model_validate(result['project'])
    assert len(a.schematics)==3 and a.id==b.id
    assert a.metadata['pins'].keys()==b.metadata['pins'].keys()
    assert json.loads(b.changes[0].before_snapshot)==json.loads(json.dumps(raw['pages']))
    assert json.loads(b.changes[0].after_snapshot)==json.loads(json.dumps(result['pages']))
    assert {s.id for s in a.schematics}=={s.id for s in b.schematics}
    assert len({n.id for s in a.schematics for n in s.nets})==13
    assert len({c.id for s in a.schematics for c in s.components})==13
    assert len(b.metadata['pins'])==36
    for s in b.schematics:
        for n in s.nets:
            for i in n.pin_ids:
                pin=b.metadata['pins'][i]
                assert pin['net_id']==n.id and pin['component_id'] in {c.id for c in s.components}


@pytest.mark.parametrize('value',[[],['555 100Hz'],[''],['LDO 12V'],['555 闪烁 LED']*9,['x'*181]])
def test_reject_input(value):
    assert TestClient(app).post('/api/schematic/preview',json={'requests':value}).status_code==422


def test_book():
    client=TestClient(app)
    examples=client.get('/api/schematic/examples').json()
    assert list(examples.values())==TEXTS
    r=client.post('/api/schematic/preview',json={'requests':TEXTS,'optimize':True})
    assert r.status_code==200
    assert [p['profile'] for p in r.json()['pages']]==CASES
    assert r.json()['project']['metadata']['scope']=='PREVIEW_ONLY'
