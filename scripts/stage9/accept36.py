"""Offline regression and negative tests. Synthetic quote lines never leave this test."""
import base64
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile
from unittest.mock import patch
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT/"brain")]
import accept33
import connector35
import evidence34
import mixed31 as m
import review36
import studio


def rpc(project, previous=None, book=None, count=100, **extra):
    body = dict(op="review36", archive=project["archive"], previous=previous and previous["archive"],
                count=count, book=book, **extra)
    reply = studio.handle_reopen(json.dumps(body,ensure_ascii=False).encode())
    assert reply["release"] is False
    return reply


def synthetic(project):
    template = deepcopy(project["quoteTemplate"])
    template.update(vendor="FICTIONAL TEST ONLY", terms="unit test", date="2026-01-01", taxIncluded=True)
    bind = template["connector"]
    bind.update(code="C999999999999", reviewSHA256="a"*64, mechanicalChecked=True, pinOrderChecked=True)
    for item in [*template["offers"].values(), bind["offer"]]:
        item.update(tiers=[[1,100]], moq=1, multiple=1, stockSnapshot=10000, evidenceSHA256="b"*64)
    template["offers"]["C25804"]["tiers"] = [[1,80]]
    return template


def run(output=None):
    a,b=accept33.case(accept33.CASES[0])
    c,d=accept33.case(accept33.CASES[1])
    for project in (a,b,c,d):
        info=project["native"]
        assert info["runNow"] is False and info["release"] is False
        assert info["status"] == ("ARCHIVED_MATCH" if project in (b,d) else "PENDING")
        if info["status"] == "ARCHIVED_MATCH":
            assert [(v["checks"],v["issues"],v["airwires"]) for v in info["evidence"]["rounds"]]==[(126,0,0)]*2
        group=project["connectors"]
        assert group["compatibleDimensions"] and group["binding"]=="UNBOUND"
        assert len(group["sites"])==len(project["spec"]["lanes"])*2
        assert all(s["returnNet"]=="GND" and s["match"] for s in group["sites"])
    assert d["connectors"]["sites"][-1]["signal"]=="TAP4"
    raw=base64.b64decode(b["archive"])
    with patch.object(evidence34,"PIN","0"*64):
        assert evidence34.native(raw,b["file"])["status"]=="PENDING"
    for change in ("repack","project2.json",b["file"][:-6]+".epru"):
        buf=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(raw)) as original,zipfile.ZipFile(buf,"w") as new:
            for k in original.namelist():
                new.writestr(k,original.read(k)+(b" " if k==change else b""))
        item=buf.getvalue()
        report=evidence34.native(item,b["file"])
        if change=="repack":
            assert report["status"]=="ARCHIVED_MATCH" and not report["exactDownload"]
            repack=m.recover(base64.b64encode(item).decode())
            q=rpc(repack,a)["quote"]
            assert q["current"]["sha256"]==hashlib.sha256(item).hexdigest()
            assert q["referenceDelta"]==-5700
        else:
            assert report["status"]=="PENDING"
            assert rpc(dict(archive=base64.b64encode(item).decode()))["status"]=="BLOCKED"
    print("S34 archived content, repackage, registry and changed-member controls MATCH",flush=True)
    full=synthetic(a)
    real=deepcopy(b["rows"])
    custom=rpc(b,a,json.dumps(full))["quote"]
    assert custom["current"]["scenarioBOM"]==114000 and custom["previous"]["scenarioBOM"]==120000
    assert custom["referenceDelta"]==-6000 and custom["binding"]=="USER_SCENARIO_ONLY"
    assert custom["current"]["fullTotal"] is None and custom["verifiedSavings"] is None
    assert custom["allowPurchase"] is False and custom["status"]=="INCOMPLETE"
    for key,bad in [("mechanicalChecked",False),("pinOrderChecked",1),("manufacturer","unknown"),
                    ("mpn","unknown"),("refs",["J1","J2"]),("code","C25804"),("reviewSHA256","")]:
        source=deepcopy(full)
        source["connector"][key]=bad
        try: connector35.validate_book(source,[a,b])
        except (ValueError,AssertionError,RuntimeError): pass
        else: raise AssertionError(key)
    assert rpc(a,book=a["quoteTemplate"])["reason"]=="BAD_QUOTE"
    assert rpc(a,book='{"x":0,"x":1}')["reason"]=="BAD_QUOTE"
    assert rpc(a,override=True)["reason"]=="FIELDS"
    assert b["rows"]==real
    print("S35 connector scope, 7 invalid bindings, empty template and conditional BOM MATCH",flush=True)
    q1=rpc(a)["quote"]
    q2=rpc(b,a)["quote"]
    q4=rpc(d,c)["quote"]
    opt=q1["option"]
    assert opt["decision"]=="PREVIEW" and opt["referenceDelta"]==-5700
    assert opt["refs"]==["R11","R21","R23"] and opt["text"]==accept33.SWAP
    assert q2["option"]["decision"]=="KEEP" and q2["option"]["text"] is None
    assert q2["referenceDelta"]==-5700 and q2["current"]==opt["alternative"]
    assert q4["referenceDelta"] is None and q4["reason"]=="CIRCUIT_CHANGED"
    for quote in (q1,q2,q4):
        assert quote["current"]["scenarioBOM"] is None and quote["verifiedSavings"] is None
        assert quote["current"]["missing"]=={"UNBOUND":"UNBOUND"} and not quote["allowPurchase"]
    for kind in ("stock","missing","reverse","equal"):
        t=deepcopy(full)
        if kind=="stock": t["offers"]["C25804"]["stockSnapshot"]=299
        if kind=="missing": del t["offers"]["C25804"]
        if kind in ("reverse","equal"): t["offers"]["C25804"]["tiers"]=[[1,120 if kind=="reverse" else 100]]
        o=review36.review(a,None,100,t)["option"]
        assert o["text"] is None and o["decision"]==("PRICE_GAP" if kind in ("stock","missing") else "KEEP")
    assert rpc(a,count=True)["reason"]=="COUNT"
    assert rpc(a,count=301)["quote"]["current"]["lines"]["C98220"]["orderQty"]==1000
    rejected=rpc(d,book=json.dumps(a["quoteTemplate"]))
    assert rejected["reason"]=="BAD_QUOTE" and "quote" not in rejected
    restored=rpc(d)["quote"]
    assert restored["current"]["pricedSubtotal"]==30600 and restored["previous"] is None
    if output:
        output.mkdir(parents=True,exist_ok=True)
        for k,obj in dict(a=a,b=b,c=c,d=d,q1=q1,q2=q2,q4=q4,rejected=rejected,restored=restored).items():
            (output/(k+".json")).write_text(json.dumps(obj,ensure_ascii=False),"utf8")
    print("S36 price, quantity, stock, topology, same-circuit preview and reversal MATCH | release=false")


if __name__=="__main__":
    if not __debug__: raise SystemExit("No -O")
    run(Path(sys.argv[1]) if len(sys.argv)>1 else None)
