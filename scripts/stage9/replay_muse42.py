"""Reconcile the two original S42 ZIPs offline. A note is not a DRC report."""
import base64
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
from zipfile import ZipFile

SENT = "9fe5bd010fe6d176b1dbf26b61040e71f105efdbefdec4d85713f184aa30779e"
RETURN = "e18b9166e65f7642ab07c44249a4446e9ee8442d5439ea3ed4dd5c13f3361a45"
ROOT = "costpilot-s42-return/"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def offline(event, args):
    if event.startswith("socket."):
        raise RuntimeError("offline replay")


def locked(path, pin):
    data = Path(path).read_bytes()
    if sha(data) != pin:
        raise ValueError("Input revision mismatch")
    z = ZipFile(io.BytesIO(data))
    assert not z.testzip() and len(z.namelist()) == len(set(z.namelist()))
    return z


def logs(z):
    text = z.read(ROOT+"workbench-log.txt").decode()
    parts = re.split("^---(.+?)---$", text, flags=re.M)
    steps = dict(zip(parts[1::2],parts[2::2]))
    assert "OK 纯国产停止" in parts[0] and "OK 取消后原版不变" in parts[0]
    for step in ["MISSING.json calc","SHORT.json calc","2331"]:
        page = steps[step]
        assert "可比 0 / 2 组" in page and "停止推荐" in page and "确认应用此方案" not in page
    assert "2331 套" in steps["2331"]
    demo = steps["DEMO.json calc"]
    assert demo.index("15.0000 → 15.0000 CNY") < demo.index("CLEARED after DEMO.json") < demo.index("MISS DEMO")
    assert "15.0000" not in steps["CLEARED"]
    assert "12.6600 → 12.2300 USD" in steps["100"] and "方案含 50 V" in steps["100"]
    assert "100.00% 12 / 12" in steps["APPLIED"] and "同电路参考差额 -0.4300" in steps["REPRICE"]
    assert "MISS 差额-0.43b :: −0.4300" in steps["REPRICE"]
    assert "CP42_FVL_Y_N.epro2" in steps["UNDO"] and "66.67%" in steps["UNDO"]
    assert "CP42_FVL_H_G.epro2" in steps["REDO"] and "100.00%" in steps["REDO"]
    shots = [n for n in z.namelist() if n.startswith(ROOT+"shots/") and n.endswith(".png")]
    assert len(shots)==22 and all(z.read(n).startswith(b"\x89PNG\r\n\x1a\n") for n in shots)
    return dict(workbenchScreens=len(shots),distinctScreens=len({sha(z.read(n)) for n in shots}), demoCNY="15.0000", deltaUSD="-0.4300",
                negativeCases=["missing header price","599 of 600","2331 boards"],
                missNotes=["checked after clearing DEMO","Unicode minus versus ASCII hyphen"],
                browserDigestVisible=False)


def review(sent,z,tmp):
    original, folder = tmp/"original",tmp/"return"
    sent.extractall(original)
    manifest = sent.read("SHA256SUMS").decode().splitlines()
    for line in manifest:
        digest,name = line.split("  ",1)
        assert sha(sent.read(name))==digest
    assert len(manifest)==83
    # Load code exclusively from the locked distribution. Do not execute uploads.
    sys.path[:0] = [str(original/"scripts/stage9"),str(original/"brain")]
    from check42 import check, A, B, C, m
    from accept42 import accept33, accept36, rpc
    inputs = [A,B,C,"S42_"+B+"_header.json","S39_"+B+"_comparison.json",
              "S39_"+C+"_receipt.json","S39_"+C+"_origin.json","native/after.epro2",
              "native/schematic.enet","native/pcb.enet"]
    for name in inputs:
        file = folder/name
        file.parent.mkdir(parents=True,exist_ok=True)
        file.write_bytes(z.read(ROOT+name))
    with redirect_stdout(sys.stderr):
        check(folder)
    def reopen(name):
        raw = (folder/name).read_bytes()
        response=accept33.api(op="mix33_import",archive=base64.b64encode(raw).decode())
        obj=response["project"]
        assert response["status"]=="IMPORTED" and obj["sha256"]==sha(raw) and obj["file"]==name
        return obj
    a,b,c = map(reopen,(A,B,C))
    assert [x["origin"]["mainland"] for x in (a,b,c)]==[2,8,12]
    assert c["origin"]["allMainland"] and not c["origin"]["unknown"]
    assert c["native"]["status"]=="PENDING"
    expected = {row["ref"]:(row["model"],row["supplier"]) for row in c["rows"]}
    assert len(expected)==12
    for side in ("schematic","pcb"):
        table=json.loads((folder/"native"/(side+".enet")).read_bytes())["components"]
        rows=[v["props"] for v in table.values()]
        assert {x["Designator"]:(x["Value"],x["Supplier"]) for x in rows}==expected
    for fixture in ["MISSING","SHORT","DEMO"]:
        raw=sent.read("cases/"+fixture+".json").decode()
        rep=rpc(b,mode="strict",files=[dict(format="json",text=raw)])["report"]
        if fixture=="DEMO":
            assert rep["books"][0]["winner"]["total"]["scenarioBOM"]==150000
        else:
            assert not rep["fullBOM"] and not rep["ranking"]
    large=rpc(b,count=2331,mode="strict")["report"]
    assert not large["ranking"] and large["books"][0]["baseline"]["missing"]["C5160785"]=="STOCK_SHORT"
    quote=accept36.rpc(c,b)["quote"]
    assert quote["referenceDelta"]==-4300 and quote["verifiedSavings"] is None
    for side,cost in [("previous",126600),("current",122300)]:
        total=quote[side]
        assert not total["missing"] and total["lines"]["C5160785"]["subtotal"]==99000
        assert sum(l["orderQty"]*l["unit"] for l in total["lines"].values())==cost==total["scenarioBOM"]
    note,=[n for n in z.namelist() if n.startswith(ROOT+"native/") and n.endswith(".md")]
    txt=z.read(note).decode()
    assert all(v in txt for v in ["10:51:57","10:53:22","重开双标签同屏","飞线0"])
    assert not any(n.startswith(ROOT+"native/") and n.endswith((".png",".pdf")) for n in z.namelist())
    return dict(sentSHA256=SENT,returnSHA256=RETURN,manifest=len(manifest),
                files=sum(not f.is_dir() for f in z.infolist()),log=logs(z),
                importSHA256={x["file"]:x["sha256"] for x in (a,b,c)},
                nativeExportSHA256=sha((folder/"native/after.epro2").read_bytes()),
                nets=7,pins=24,parts=12,gndFills=2,mainlandByReference=[2,8,12],
                boards=100,componentsUSD=["12.6600","12.2300"],headerUSD="9.9000",
                nativeStructure="MATCH",nativeVisualEvidence="PENDING",previous391="NOT_INCLUDED",
                museStatementOnly=dict(schematicIssues=0,pcbTimes=["10:51:57","10:53:22"],
                                       checksEach=126,issuesEach=0,unrouted=0),
                mechanicalFit="UNVERIFIED",verifiedSavings=None,status="INCOMPLETE",release=False)


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=3:
        raise SystemExit("python -I -B replay_muse42.py CostPilot_S42_Muse.zip Muse_return_S42.zip")
    sys.addaudithook(offline)
    with locked(sys.argv[1],SENT) as sent,locked(sys.argv[2],RETURN) as z,tempfile.TemporaryDirectory() as td:
        print(json.dumps(review(sent,z,Path(td)),indent=2))
