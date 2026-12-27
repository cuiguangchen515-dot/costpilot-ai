"""Exercise the public API offline and check CP42 compatibility and refusal paths."""
import base64
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from accept39 import m,studio,rpc,accept33,accept36
import header40 as h
import optimize39


def header(p, **kwargs):
    body=dict(op="header42",archive=p["archive"],**kwargs)
    out=studio.handle_reopen(json.dumps(body).encode())
    assert out["release"] is False
    return out


def synthetic(p, stock=1000):
    book=deepcopy(p["supplyTemplates"]["json"])
    assert "connector" not in book and len(book["offers"])==11
    book.update(vendor="DEMO",terms="test only",date="2026-01-01",taxIncluded=True)
    for code,line in book["offers"].items():
        line.update(stockSnapshot=stock if code==h.CODE else 20000,moq=1,multiple=1,
                    evidenceSHA256="e"*64,tiers=[[1,200 if code==h.CODE else 50]])
    return book


def run(out=None):
    a=accept33.apply(accept33.START)
    assert rpc(a,mode="strict")["report"]["books"][0]["decision"]=="ORIGIN_BLOCKED"
    preview=header(a)
    assert preview["status"]=="PREVIEW" and preview["report"]["originAfter"]["mainland"]==8
    assert header(a,confirm="stale")["reason"]=="STALE"
    assert header(a,code=h.CODE)["reason"]=="FIELDS"
    move=header(a,confirm=preview["ticket"])
    b=move["project"]
    assert b["file"]=="CP42_FVL_Y_N.epro2" and b["origin"]["unknown"]==0
    assert b["geometry"]!=a["geometry"] and b["counts"]==a["counts"]
    assert header(b)["status"]=="BLOCKED"
    assert b["connectors"]["mechanicalFit"]=="UNVERIFIED"
    assert b["native"]["status"]=="PENDING" and b["connectors"]["code"]==h.CODE
    assert accept36.rpc(b,a)["quote"]["referenceDelta"] is None
    print("S40 MATCH | header migration, new pads, endpoint and net audits, stale/duplicate blocked",flush=True)
    pick=rpc(b,mode="strict")
    report=pick["report"]
    row,=report["books"]
    assert report["fullBOM"] and report["status"]=="INCOMPLETE" and report["verifiedSavings"] is None
    assert row["eligible"]==len(row["candidates"])==2
    assert row["baseline"]["scenarioBOM"]==126600 and row["winner"]["total"]["scenarioBOM"]==122300
    line=row["baseline"]["lines"][h.CODE]
    assert (line["need"],line["orderQty"],line["threshold"],line["subtotal"])==(600,600,600,99000)
    assert rpc(b,count=101,mode="strict",confirm=pick["ticket"],vendor="LCSC")["reason"]=="PRICE_DRIFT"
    assert rpc(b,mode="cost",confirm=pick["ticket"],vendor="LCSC")["reason"]=="PRICE_DRIFT"
    for count,qty,price in [(1,20,248),(33,200,194),(100,600,165),(101,620,165),(2330,13980,125)]:
        item=optimize39.plan(b,count,[],"cost")["books"][0]["baseline"]["lines"][h.CODE]
        assert (item["orderQty"],item["unit"])==(qty,price)
    assert not rpc(b,count=2331,mode="strict")["report"]["fullBOM"]
    def local(book):
        return rpc(b,files=[dict(format="json",text=json.dumps(book))],mode="strict")
    assert local(synthetic(b))["report"]["books"][0]["winner"]["total"]["scenarioBOM"]==150000
    bad=synthetic(b)
    bad["offers"].pop(h.CODE)
    for book in (bad,synthetic(b,599)):
        rep=local(book)["report"]
        assert not rep["fullBOM"] and not rep["ranking"] and not rep["books"][0]["winner"]
    assert local(dict(synthetic(b),connector=a["quoteTemplate"]["connector"]))["status"]=="BLOCKED"
    print("S41 MATCH | full BOM, CNY test, missing, stock, tiers, count and scope guards",flush=True)
    applied=rpc(b,mode="strict",vendor="LCSC",confirm=pick["ticket"])
    c=applied["project"]
    assert c["file"]=="CP42_FVL_H_G.epro2" and c["origin"]["mainland"]==12
    assert c["origin"]["allMainland"] and c["geometry"]==b["geometry"]
    assert c["native"]["status"]=="PENDING" and c["origin"]["byCode"][h.CODE]["manufacturingSite"] is None
    assert accept36.rpc(c,b)["quote"]["referenceDelta"]==-4300
    assert rpc(c,mode="strict")["report"]["books"][0]["decision"]=="KEEP"
    assert m.recover(c["archive"])==c
    changed=accept33.apply("把CH1改成两级低通",c["spec"])
    assert changed["spec"]["header"]==h.CODE and changed["origin"]["allMainland"]
    for lanes in ["VV","TLFV","TTTT"]:
        obj=m.generate(dict(lanes=lanes,family="Y",header=h.CODE))
        assert len(obj["connectors"]["sites"])==len(lanes)*2
        assert m.recover(obj["archive"])==obj
        assert optimize39.plan(obj,100,[],"strict")["books"][0]["winner"]["origin"]["allMainland"]
    raw=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(c["archive"]))) as old,zipfile.ZipFile(raw,"w",8) as new:
        for name in old.namelist():
            value=old.read(name)
            if name.endswith(".epru"):value=value.replace(b"C5160785",b"C5160786")
            new.writestr(name,value)
    assert accept33.api(op="mix33_import",archive=base64.b64encode(raw.getvalue()).decode())["status"]=="BLOCKED"
    if out:
        out.mkdir(exist_ok=True,parents=True)
        for p in (a,b,c):(out/p["file"]).write_bytes(base64.b64decode(p["archive"]))
        for name,data in [("S42_"+b["file"]+"_header",move["receipt"]),("S39_"+b["file"]+"_comparison",report),
                          ("S39_"+c["file"]+"_receipt",applied["receipt"]),
                          ("S39_"+c["file"]+"_origin",dict(file=c["file"],sha256=c["sha256"],
                          scope="BRAND_BY_REFERENCE",origin=c["origin"],release=False)),
                          ("DEMO",synthetic(b)),("MISSING",bad),("SHORT",synthetic(b,599))]:
            (out/(name+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2),"utf8")
    print("S42 MATCH | strict 12/12, reprice -0.43 USD, reopen, edit, 2/3/4 lanes, drift blocked | release=false")


if __name__=="__main__":
    if not __debug__:raise SystemExit("No -O")
    run(Path(sys.argv[1]) if len(sys.argv)>1 else None)
