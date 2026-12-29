"""Verify the archived S33 supplement against the original downloaded project and API output."""
import base64
import hashlib
import json
from pathlib import Path
import sys

PROJECT = "CP33_FVFL_U.epro2"
SHA = "65f0cfca0592dce73e174947c319339703ff9306c693240f8ac5b07ce26a3a5a"
HASHES = {
    PROJECT: SHA,
    "quad_reopened.png": "460680f4535b7ca09984646e0573a41b76d7dd2611953cbde2c26defb0eb4420",
    "result.json": "67a872a4a208d3d8f3c982416d689795364a2dd5bd96506a1c829cd0db7261fa",
    "audit.json": "343aee6c4dbb17a5561a57bf54abf9d16edb7d2dc1041fa07060304a68b06a13",
    "quad_reopen.json": "958ec4b9d7bde49ef96a88d606362dae0b3704eebe6ded8c81d8771f881f0c8c",
}


def require(value, message):
    if not value:
        raise ValueError(message)


def check_page(record, project):
    blank, opened, final = (record[k] for k in ("blank_text_head", "after_import_head", "final_text"))
    require("重开 CP33" in blank and not any(t in blank for t in
            (".epro2", "修改混合板", "导出", "撤销", "未识别指令")), "not a fresh page")
    for text in (opened, final):
        require(all(v in text.splitlines() for v in (PROJECT, "修改混合板 · V1", "D41", "RED",
                "CH1 / LP1 / 1591.549 Hz", "CH2 / DIV / VIN x 0.5", "CH3 / LP1 / 1591.549 Hz",
                "CH4 / RED / ANODE TAP", "CostPilot AI · release=false")), "import state mismatch")
        require("34 × 42 mm · 16 件 · 9 网" in text and "未识别指令" not in text, "board state mismatch")
        nets = text.split("全部网络\n", 1)[1].split("\nC11\n", 1)[0].splitlines()
        require(sorted(nets) == sorted("GND IN1 IN2 IN3 IN4 OUT1 OUT2 OUT3 TAP4".split()), "net mismatch")
    require(final.splitlines().count(SHA) == 1, "displayed digest mismatch")
    bom = final.split("查看 BOM 和工程散列\n" + SHA + "\n", 1)[1].split("\n物料核价", 1)[0]
    rows = [line.split("\u3000") for line in bom.splitlines() if line.strip()]
    require(len(rows) == 16 and rows == [[row[k] for k in ("ref", "value", "model", "supplier")]
            for row in project["rows"]], "BOM mismatch")
    require(sum(row[-1] == "UNBOUND" for row in rows) == 8, "connector binding changed")
    require(len(record["checks"]) == 7 and all(x is True for x in record["checks"].values()), "Muse checks failed")


def verify(root):
    raw = {n: (root/n).read_bytes() for n in HASHES}
    for n, expected in HASHES.items():
        require(hashlib.sha256(raw[n]).hexdigest() == expected, "unexpected bytes in " + n)
    api = json.loads(raw["quad_reopen.json"])
    project = api["project"]
    require(api["status"] == "IMPORTED" and api["release"] is False, "API status mismatch")
    require(base64.b64decode(project["archive"], validate=True) == raw[PROJECT] and
            project["sha256"] == SHA and project["file"] == PROJECT, "wrong archive")
    check_page(json.loads(raw["result.json"]), project)
    audit = json.loads(raw["audit.json"])
    require(audit["cases"]["quad"]["versions"][-1]["sha256"] == SHA, "V2 mismatch")
    for name, pins in (("trio", 24), ("quad", 32)):
        case = audit["cases"][name]
        require(case["pins"] == pins and case["normalizedNative"] == "MATCH" and
                case["schematicIssues"] == 0 and case["pcbChecksPerRound"] == 126 and
                case["pcbIssues"] == case["airwires"] == [0, 0], "native report mismatch")
    print("S33 MATCH | fresh import V1 | 16 BOM rows | 9 nets | 7 Muse checks | release=false")


if __name__ == "__main__":
    verify(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent)
