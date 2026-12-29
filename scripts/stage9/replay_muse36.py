"""Replay the frozen S36 return. Only read data, never execute returned scripts."""
import base64
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "brain"))
import mixed31
import studio


def sha(data):
    return hashlib.sha256(data).hexdigest()


def members(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        assert len(z.infolist()) == len(set(z.namelist())) == 2
        return {k: z.read(k) for k in z.namelist()}


def verify(sent, returned, s33):
    if not __debug__:
        raise RuntimeError("Use Python without -O")
    assert sha(sent.read_bytes()) == "23c0d926762d5ff80198aab9169a70bddc8d410e189075d8b174f8c39de18116"
    assert sha(returned.read_bytes()) == "26e3c4a6a9c12cd3419fdcf5258d6b42fce6a53aa89ddba9acaea6d09ffce591"
    assert sha(s33.read_bytes()) == "87d748631e2a604f7cad0605d2f67a67cbc5896f349b46d430981efdaf35b7db"
    with zipfile.ZipFile(sent) as delivery, zipfile.ZipFile(returned) as z, zipfile.ZipFile(s33) as archive:
        assert len(z.infolist()) == len(set(z.namelist())) == 50 and z.testzip() is None
        def work(name):
            return z.read("workbench/" + name)
        result = json.loads(work("checks.json"))
        failed = [k for k,v in result["checks"].items() if v is not True]
        assert not result["passed"] and len(result["checks"]) == 39 and failed == ["7_empty_template_error"]
        page, pictures = {}, {}
        for i in range(1,20):
            name, = [n[:-4] for n in z.namelist() if n.startswith(f"workbench/{i:02d}_") and n.endswith(".txt")]
            page[i] = z.read(name+".txt").decode()
            image = z.read(name+".png")
            assert image.startswith(b"\x89PNG\r\n\x1a\n")
            pictures[i] = sha(image)
        assert pictures[17] == "2753b7e3ec81e1aaea2466e65a608d464c6999fe0dd558a271fd20bc1c4b6b3f"
        files = {}
        for item in result["downloads"]:
            data = work("downloads/"+item["filename"])
            assert sha(data) == item["sha256"] and len(data) == item["bytes"]
            files[item["label"]] = json.loads(data)

        def original(family):
            name = f"CP33_FVL_{family}.epro2"
            blob = archive.read("workbench/trio/" + name)
            assert members(blob) == members(delivery.read("cases/" + name))
            return mixed31.recover(base64.b64encode(blob).decode())

        a,b = original("Y"),original("U")
        d = mixed31.recover(base64.b64encode(delivery.read("cases/CP33_FVFL_U.epro2")).decode())
        assert files["quote_template"] == a["quoteTemplate"]
        def quote(obj, prior=None, book=None):
            payload = dict(op="review36",archive=obj["archive"],previous=prior and prior["archive"],count=100,book=book)
            response = studio.handle_reopen(json.dumps(payload).encode())
            assert response["release"] is False
            return response
        first = quote(a)["quote"]
        assert first["option"]["refs"] == ["R11","R21","R23"] and first["option"]["referenceDelta"] == -5700
        actual = files["trio_quote_record"]
        calc = json.loads(json.dumps(quote(b,a)["quote"]))
        # The auto-generated alternative can have different ZIP metadata on Windows.
        # Check both member streams and both recorded file hashes before comparing.
        alt = mixed31.generate(a["spec"])
        assert members(base64.b64decode(alt["archive"])) == members(base64.b64decode(a["archive"]))
        assert calc["option"]["alternative"]["sha256"] == alt["sha256"]
        assert actual["quote"]["option"]["alternative"]["sha256"] == a["sha256"]
        calc["option"]["alternative"]["sha256"] = a["sha256"]
        assert actual == dict(release=False,openedSHA256=b["sha256"],quote=calc)
        assert calc["current"]["pricedSubtotal"] == 21900 and calc["previous"]["pricedSubtotal"] == 27600
        assert calc["verifiedSavings"] is None and calc["referenceDelta"] == -5700
        assert calc["allowPurchase"] is False and calc["status"] == "INCOMPLETE"
        assert not any(".epro2" in page[i] for i in (1,12))
        assert "确认生成原理图和 PCB" in page[2] and a["file"] in page[3]
        assert "原生 DRC 待验" in page[4] and "2.7600" in page[5] and "0.5700" in page[5]
        assert a["file"] in page[6] and b["file"] not in page[6] and "厚声 C25804" in page[6]
        assert b["file"] in page[7] and "已计价物料小计" not in page[7]
        for row in b["native"]["evidence"]["rounds"]:
            assert row["sha256"] in page[8] and row["time"] in page[8]
        assert "2.7600 → 2.1900" in page[9] and "-0.5700" in page[9]
        assert page[4] == page[10] and page[7] == page[11]
        assert d["file"] in page[13] and "16 件 · 9 网" in page[13] and "历史双轮通过" in page[13]
        for obj,i in ((a,4),(d,14)):
            for site in obj["connectors"]["sites"]:
                assert site["ref"]+"\t"+site["signal"]+" / GND" in page[i]
        rejection = quote(d,book=json.dumps(files["quote_template"]))
        assert rejection["status"] == "BLOCKED" and rejection["reason"] == "BAD_QUOTE" and "quote" not in rejection
        warning = "请检查含税条件、报价日期、型号、接插件位号和凭证字段。未核对接插件时请移除 connector 整项。"
        assert warning not in page[16] and page[17].replace("\n"+warning+"\n\n","") == page[16] and warning in page[17]
        assert warning in page[18] and warning not in page[19]
        assert all("已计价物料小计" not in page[i] and "导出核价记录" not in page[i] for i in (16,17,18))
        assert page[15] == page[19] and pictures[15] == pictures[19] and "3.0600" in page[19]
        assert quote(d)["quote"]["current"]["pricedSubtotal"] == 30600
    return dict(release=False,sourceSHA256=sha(returned.read_bytes()),originalPass=38,originalTotal=39,
                originalFailed=failed,review="PASS_ORIGINAL_SEVEN_SCENARIOS",reviewedScreenshot=pictures[17],
                originalWarning=warning,oldWarningPersistsAfterRemove=True,quoteError=rejection["reason"],
                quoteRecomputed=True,alternativeZIP="MEMBERS_MATCH",fullQuote="INCOMPLETE",verifiedSavings=None)


if __name__=="__main__":
    print(json.dumps(verify(*map(Path,sys.argv[1:])),ensure_ascii=False,indent=2))
