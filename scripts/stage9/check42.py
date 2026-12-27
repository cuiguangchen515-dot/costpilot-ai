"""Offline receipt and native-return checker. Screenshots and both DRC results still need review."""
import base64
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from accept42 import header, rpc, m, h
from check33 import verify_one
from providers import strict
from reentry22 import normalized

A="CP33_FVL_Y.epro2"
B="CP42_FVL_Y_N.epro2"
C="CP42_FVL_H_G.epro2"


def check(folder):
    def load(name):
        obj=m.recover(base64.b64encode((folder/name).read_bytes()).decode())
        assert obj["file"]==name
        return obj
    def exact(name,expected):
        assert strict((folder/(name+".json")).read_bytes())==json.loads(json.dumps(expected)),name
    a,b,c=map(load,[A,B,C])
    # Different zlib versions may serialize identical project members differently.
    # recover() already compared both uncompressed members with a trusted rebuild.
    move=header(a)["report"]
    assert move["current"]==B and b["origin"]==move["originAfter"]
    exact("S42_"+B+"_header",dict(move,currentSHA256=b["sha256"]))
    q=rpc(b,mode="strict")
    exact("S39_"+B+"_comparison",q["report"])
    applied=rpc(b,mode="strict",confirm=q["ticket"],vendor="LCSC")
    assert applied["project"]["spec"]==c["spec"]
    receipt=applied["receipt"]
    receipt["currentSHA256"]=receipt["current"]["sha256"]=c["sha256"]
    exact("S39_"+C+"_receipt",receipt)
    exact("S39_"+C+"_origin",dict(file=C,sha256=c["sha256"],scope="BRAND_BY_REFERENCE",
                                     origin=c["origin"],release=False))
    print("MATCH S42 browser downloads | 12/12, 12.6600 -> 12.2300 USD | release=false")
    native=folder/"native"
    if not native.exists():
        print("PENDING native DRC, schematic, export, nets and reopen")
        return
    verify_one(native,c["spec"])
    doc=m.c.docs(native/"after.epro2")
    assert normalized(doc)==normalized(m.compose(c["spec"])),"DRIFT"
    pcb=m.c.bridge.pcb_of(doc)
    assert h.inspect(doc,c["rows"],m.c.pin_map(pcb))==c["connectors"]
    areas=dict(m.items(pcb,"POUR"))
    fills=m.items(pcb,"POURED")
    assert len(fills)==2 and {areas[json.loads(k)[1]]["layerId"] for k,v in fills
        if v["pourFill"] and areas[json.loads(k)[1]]["netName"]=="GND"}=={1,2}
    print("MATCH S42 native project, header, netlists and fills | review DRC and tabs separately")


if __name__=="__main__":
    if not __debug__:raise SystemExit("No -O")
    check(Path(sys.argv[1]))
