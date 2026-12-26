"""Cross-check the S39 workbench evidence and optionally a fresh native export."""
import base64
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from check33 import verify_one
from accept39 import rpc
import mixed31 as m
from providers import strict


def read(folder, name):
    return strict((folder/name).read_text("utf-8-sig"))


def check(folder):
    def load(name):
        return m.recover(base64.b64encode((folder/name).read_bytes()).decode())
    a=load("CP33_FVL_Y.epro2")
    b=load("CP39_FVL_H_G.epro2")
    result=rpc(a,mode="domestic")
    assert json.loads(json.dumps(result["report"]))==read(folder,"S39_CP33_FVL_Y.epro2_comparison.json")
    record=read(folder,"S39_CP39_FVL_H_G.epro2_receipt.json")
    applied=rpc(a,mode="domestic",confirm=result["ticket"],vendor="LCSC")
    expected=applied["receipt"]
    # m.recover matched both member streams. Check actual opened archive hashes.
    assert b["spec"]==applied["project"]["spec"]
    expected.update(currentSHA256=b["sha256"])
    expected["current"]["sha256"]=b["sha256"]
    assert record==expected
    census=read(folder,"S39_CP39_FVL_H_G.epro2_origin.json")
    assert census==dict(file=b["file"],sha256=b["sha256"],scope="BRAND_BY_REFERENCE",origin=b["origin"],release=False)
    assert b["origin"]["mainland"]==6 and b["origin"]["unknown"]==6
    print("MATCH browser artifacts and prices | native evidence separate | release=false")
    if (folder/"native").is_dir():
        native=folder/"native"
        verify_one(native,b["spec"])
        doc=m.c.docs(native/"after.epro2")
        assert len(m.items(m.c.bridge.pcb_of(doc),"POURED"))==2
        print("MATCH project and two netlists, two fills | manually inspect both DRC rounds")


if __name__=="__main__":
    if not __debug__:raise SystemExit("No -O")
    check(Path(sys.argv[1]))
