"""S37-S39 repeatable offline acceptance. No supplier credentials or outbound requests."""
import base64
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import sys
import zipfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path[:0]=[str(HERE),str(ROOT/"brain")]
import accept33
import accept36
import flow33
import mixed31 as m
import optimize39
import studio
import supply38


def rpc(obj,files=None,count=100,**extra):
    body=dict(op="source39",archive=obj["archive"],count=count,files=[] if files is None else files,**extra)
    response=studio.handle_reopen(json.dumps(body,ensure_ascii=False).encode())
    assert response["release"] is False
    return response


def fixture(a,vendor="TEST-A"):
    book=accept36.synthetic(a)
    book.update(vendor=vendor)
    for code,price in (("C327204",70),("C137754",60)):
        offer=a["supplyTemplates"]["json"]["offers"][code]
        book["offers"][code]=dict(offer,tiers=[[1,price]],moq=1,multiple=1,stockSnapshot=9999,evidenceSHA256="c"*64)
    return book


def as_csv(raw):
    out=io.StringIO()
    writer=csv.writer(out)
    writer.writerow(supply38.HEADER)
    for code,line in raw["offers"].items():
        for threshold,price in line["tiers"]:
            writer.writerow([raw["vendor"],raw["date"],raw["terms"],"CNY","true",code,line["model"],
                line["stockSnapshot"],line["moq"],line["multiple"],threshold,price,line["evidenceSHA256"]])
    return dict(format="csv",text=out.getvalue())


def file(data):
    return dict(format="json",text=json.dumps(data))


def run(out=None):
    a=accept33.apply(accept33.START)
    assert len(a["library37"])==4 and sum(len(g["choices"]) for g in a["library37"])==7
    preview=rpc(a)
    report=preview["report"]
    row,=report["books"]
    assert row["eligible"]==len(row["candidates"])==8
    assert row["baseline"]["pricedSubtotal"]==27600
    winner=row["winner"]
    assert winner["delta"]==-6500 and winner["total"]["pricedSubtotal"]==21100
    assert [v["new"] for v in winner["changes"]]==["C25804","C327204"]
    assert winner["total"]["missing"]=={"UNBOUND":"UNBOUND"}
    assert not report["fullBOM"] and report["verifiedSavings"] is None and not report["allowPurchase"]
    generated=rpc(a,confirm=preview["ticket"],vendor="LCSC")
    b=generated["project"]
    assert generated["receipt"]["currentSHA256"]==b["sha256"] and b["file"]=="CP39_FVL_U_K.epro2"
    assert b["native"]["status"]=="PENDING" and b["geometry"]==a["geometry"] and b["diagram"]==a["diagram"]
    assert accept33.api(op="mix33_import",archive=b["archive"])["project"]==b
    restored=accept36.rpc(b,a)["quote"]
    assert restored["referenceDelta"]==-6500 and restored["verifiedSavings"] is None
    after=rpc(b)
    assert after["report"]["books"][0]["decision"]=="KEEP"
    assert rpc(b,confirm=after["ticket"],vendor="LCSC")["reason"]=="NO_IMPROVEMENT"
    assert rpc(a,count=101,confirm=preview["ticket"],vendor="LCSC")["reason"]=="PRICE_DRIFT"
    assert rpc(b,confirm=preview["ticket"],vendor="LCSC")["reason"]=="PRICE_DRIFT"
    assert rpc(a,count=True)["status"]=="BLOCKED"
    assert rpc(a,rows=[])["status"]=="BLOCKED"
    assert flow33.interpret("10k电阻改用国巨",b["spec"])["cap"]=="C327204"
    assert "cap" not in flow33.interpret("CH1改为红灯",b["spec"])
    buff=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(b["archive"]))) as z,zipfile.ZipFile(buff,"w",8) as new:
        for n in z.namelist():
            new.writestr(n,z.read(n).replace(b"C327204",b"C285099"))
    assert rpc(dict(archive=base64.b64encode(buff.getvalue()).decode()))["reason"]=="UNSUPPORTED_IMPORT"
    print("S37 MATCH | 7 codes, 4 changed refs, CP39 roundtrip, file and stale preview guards",flush=True)

    x=fixture(a)
    y=fixture(a,"TEST-B")
    y["offers"]["C327204"]["stockSnapshot"]=0
    y["offers"]["C25804"]["tiers"]=[[1,90]]
    user=rpc(a,[file(x),file(y)])
    rr=user["report"]
    assert rr["ranking"]==["TEST-A","TEST-B"] and rr["fullBOM"]
    assert rr["books"][0]["winner"]["total"]["scenarioBOM"]==107000
    assert rr["books"][1]["eligible"]==4 and rr["books"][1]["winner"]["total"]["scenarioBOM"]==113000
    assert all(r["winner"]["total"]["fullTotal"] is None for r in rr["books"])
    customer=rpc(a,[file(x),file(y)],confirm=user["ticket"],vendor="TEST-A")
    assert customer["project"]["file"]=="CP39_FVL_U_KP.epro2"
    assert customer["project"]["connectors"]["binding"]=="UNBOUND"
    assert customer["receipt"]["current"]["scenarioBOM"]==107000
    assert customer["receipt"]["verifiedSavings"] is None
    changed=deepcopy(x)
    changed["offers"]["C137754"]["tiers"]=[[1,59]]
    assert rpc(a,[file(changed),file(y)],confirm=user["ticket"],vendor="TEST-A")["reason"]=="PRICE_DRIFT"
    c1,c2=as_csv(x),as_csv(y)
    pair=rpc(a,[c1,c2])["report"]
    assert not pair["fullBOM"] and pair["ranking"]==rr["ranking"]
    assert pair["books"][0]["winner"]["total"]["pricedSubtotal"]==47000
    assert pair["books"][1]["winner"]["total"]["pricedSubtotal"]==53000
    bad=[[file(x),file(x)],[file(x),file(dict(y,date="2026-01-02"))],[file(x),file(dict(y,terms="different"))],
         [file(dict(x,taxIncluded=False))],[file(x),c2],[file(a["supplyTemplates"]["json"])],
         [dict(format="csv",text=a["supplyTemplates"]["csv"])],[file(x)]*5,
         [dict(format="json",text='{"vendor":"a","vendor":"b"}')],
         [dict(c1,text=c1["text"].replace("C25804","C00000"))],
         [dict(c1,text=c1["text"].replace("TEST-A","TEST-Z",1))]]
    for files in bad:
        try:supply38.read(files,a)
        except (ValueError,TypeError,RuntimeError,AssertionError):pass
        else:raise AssertionError("Invalid book accepted")
    assert rpc(a,bad[0])["reason"]=="SUPPLY_BOOK"
    print("S38 MATCH | CSV + JSON, vendor isolation, 11 invalid inputs, zero stock | synthetic only",flush=True)

    copy=deepcopy(x)
    copy["offers"]["C98220"]["stockSnapshot"]=0
    assert optimize39.plan(a,100,[file(copy)])["books"][0]["decision"]=="BASELINE_GAP"
    for sku in copy["offers"].values():
        sku.update(stockSnapshot=9999,tiers=[[1,100]])
    assert optimize39.plan(a,100,[file(copy)])["books"][0]["decision"]=="KEEP"
    assert optimize39.plan(a,301,[])["books"][0]["baseline"]["lines"]["C98220"]["orderQty"]==1000
    for lanes,n in [("VV",2),("FT",4),("LLV",4),("TFLV",8)]:
        project=m.generate(dict(lanes=lanes,family="Y"))
        trial=optimize39.plan(project,100,[])["books"][0]
        assert len(trial["candidates"])==n
        project2=optimize39.apply(project,optimize39.plan(project,100,[]),"LCSC")["project"]
        assert project2["geometry"]==project["geometry"]
    if out:
        out.mkdir(exist_ok=True,parents=True)
        for k,v in dict(a=a,preview=preview,generated=generated,after=after,pair=pair).items():
            (out/(k+".json")).write_text(json.dumps(v,ensure_ascii=False),"utf8")
        for vendor,source in (("A",c1),("B",c2)):
            (out/("TEST_"+vendor+".csv")).write_bytes(source["text"].encode("utf8"))
        (out/b["file"]).write_bytes(base64.b64decode(b["archive"]))
    print("S39 MATCH | USD 2.76 -> 2.11 partial | complete synthetic BOM, tie and coverage guards | release=false")


if __name__=="__main__":
    if not __debug__:raise SystemExit("Use Python without -O")
    run(Path(sys.argv[1]) if len(sys.argv)>1 else None)
