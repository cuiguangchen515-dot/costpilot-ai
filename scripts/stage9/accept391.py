"""Offline S39.1 checks. Verify policy and content using the same API as the workbench."""
import json
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from accept39 import rpc,accept33,accept36,flow33,fixture,file,m,optimize39
import origin39 as origin


def run(out=None):
    a=accept33.apply(accept33.START)
    assert (a["origin"]["mainland"],a["origin"]["taiwan"],a["origin"]["unknown"])==(2,4,6)
    assert a["origin"]["percent"]==16.67
    assert all(v["manufacturingSite"] is None and v["purchaseChannel"] is None
               for v in a["origin"]["byCode"].values())
    assert sum(len(x["choices"]) for x in a["selectionParts"])==10
    assert rpc(a,mode="fake")["reason"]=="MODE"
    assert rpc(a,mode="strict",origin="MAINLAND")["reason"]=="FIELDS"
    results={}
    for mode,units,share in (("cost",21000,2),("domestic",23300,6),("strict",None,None),("reliability",26800,1)):
        preview=rpc(a,mode=mode)
        report=preview["report"]
        assert report["mode"]==mode and report["verifiedSavings"] is None
        assert report["status"]=="INCOMPLETE" and report["allowPurchase"] is False
        results[mode]=preview
        row,=report["books"]
        best=row["winner"]
        if mode=="strict":
            assert best is None and row["candidates"]==[] and row["decision"]=="ORIGIN_BLOCKED"
            assert rpc(a,mode=mode,confirm=preview["ticket"],vendor="LCSC")["status"]=="BLOCKED"
            continue
        assert len(row["candidates"])==24 and best["origin"]["mainland"]==share
        assert best["total"]["pricedSubtotal"]==units and best["origin"]["total"]==12
        if mode=="reliability":
            assert all(c["minResistorVoltage"]>=75 for c in row["candidates"] if c["eligible"])
            assert best["stockFloor"]==3175
        applied=rpc(a,mode=mode,confirm=preview["ticket"],vendor="LCSC")
        assert applied["receipt"]["originBefore"]==a["origin"]
        assert applied["receipt"]["originAfter"]==best["origin"]==applied["project"]["origin"]
        assert applied["project"]["geometry"]==a["geometry"] and applied["project"]["native"]["status"]=="PENDING"
        assert applied["receipt"]["mode"]==mode and not applied["receipt"]["release"]
        print(mode,applied["project"]["file"],units,share,"/ 12",flush=True)
        if mode=="domestic":
            results["applied"]=applied
    b=results["applied"]["project"]
    assert b["file"]=="CP39_FVL_H_G.epro2" and b["origin"]["unknown"]==6
    assert accept33.api(op="mix33_import",archive=b["archive"])["project"]==b
    assert accept36.rpc(b,a)["quote"]["referenceDelta"]==-4300
    assert flow33.interpret("10k电阻改用富捷",b["spec"])==dict(lanes="FVL",family="F",limit="C286581")
    assert flow33.interpret("10k电阻改用风华高科",a["spec"])["family"]=="H"
    assert rpc(a,mode="strict",vendor="LCSC",confirm=results["cost"]["ticket"])["reason"]=="PRICE_DRIFT"
    assert rpc(a,mode="cost",vendor="LCSC",confirm=results["domestic"]["ticket"])["reason"]=="PRICE_DRIFT"
    for count,family in [(700,"H"),(701,"F")]:
        report=optimize39.plan(a,count,[],"domestic")
        best=report["books"][0]["winner"]
        assert best["spec"]["family"]==family
        if family=="F":
            assert best["delta"]==5800
            assert optimize39.apply(a,report,"LCSC")["receipt"]["referenceDelta"]==5800
    # A pricing-only connector declaration must not change hardware identity.
    custom=fixture(a)
    assert optimize39.plan(a,100,[file(custom)],"strict")["books"][0]["decision"]=="ORIGIN_BLOCKED"
    fallback=optimize39.plan(a,100,[file(custom)],"domestic")["books"][0]["winner"]
    assert fallback["origin"]["mainland"]==2 and fallback["origin"]["unknown"]==6
    assert origin.census([dict(ref="J1",supplier="C999999999")])["unknown"]==1
    assert origin.census([dict(ref="D1",supplier="C2286")])["allMainland"]
    for lanes in ["VV","FL","TLFV"]:
        part=m.generate(dict(lanes=lanes,family="Y"))
        report=optimize39.plan(part,100,[],"domestic")
        obj=optimize39.apply(part,report,"LCSC")["project"]
        assert obj["origin"]["unknown"]==2*len(lanes)
        assert obj["origin"]["total"]==len(obj["rows"])
        assert obj["origin"]["mainland"]+obj["origin"]["unknown"]==len(obj["rows"])
    if out:
        out.mkdir(exist_ok=True,parents=True)
        (out/"policies.json").write_text(json.dumps(dict(a=a,**results),ensure_ascii=False),"utf8")
        import base64
        (out/b["file"]).write_bytes(base64.b64decode(b["archive"]))
    print("MATCH S39.1 | 4 modes, supplier fallback, policy switch, 700/701, origin and roundtrip | release=false")


if __name__=="__main__":
    if not __debug__:raise SystemExit("No -O")
    run(Path(sys.argv[1]) if len(sys.argv)>1 else None)
