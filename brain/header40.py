"""DEALON 1x02 vertical SMT. Separate drawing-based CAD profile, never a mating guarantee."""
from core_tools import check

CODE = "C5160785"
MODEL = "DZ254S-11-02-48"
DRAWING = "https://www.unikeyic.com/media/datasheet/47/43/e3ff/4743e3ffc3464340382680cb14e1b43c.pdf"
SOURCE = "https://jlcpcb.com/partdetail/DEALON-DZ254S_11_0248/C5160785"
BRAND = "https://distymap.com/zh/categories/connectors"
PRICE = "https://www.lcsc.com/product-image/C5160785.html"
PROFILE = "CP42_DZ254S_11_02_48_B"
# Top view, row vertical, pin 1 upper left. Half of the 5.80 mm span
# per side is derived from the common centreline in the B layout.
LAND = {"1":(-1.45,1.27),"2":(1.45,-1.27)}
OLD = {"1":(-1.655,1.27),"2":(1.655,-1.27)}


def offer():
    return dict(model=MODEL,url=PRICE,lookupDate="2026-12-27",approxCacheAge="2 days",
                stockSnapshot=13980,moq=20,multiple=20,
                tiers=[(20,248),(200,194),(600,165),(2500,141),(10000,125),(20000,116)])


def pattern(foot, original=False):
    import mixed31 as m
    pads = m.items(foot,"PAD")
    check(len(pads)==2 and {p["num"] for _,p in pads}==set(LAND),"HEADER_PINS")
    for _,pad in pads:
        shape=pad["defaultPad"]
        check(pad["layerId"]==1 and pad["padAngle"]==0 and shape["padType"]=="RECT"
              and not pad["specialPad"] and not pad["hole"]["width"] and not pad["hole"]["height"]
              and not pad["padOffsetX"] and not pad["padOffsetY"],"HEADER_PAD")
        coords=tuple(round(x*.0254,5) for x in (pad["centerX"],pad["centerY"],shape["width"],shape["height"]))
        want=OLD[pad["num"]]+(2.51,1.) if original else LAND[pad["num"]]+(2.90,1.02)
        check(coords==want,"HEADER_PATTERN")


def install(doc,pins):
    import mixed31 as m
    b,c,items=m.b,m.c,m.items
    sch,pcb=c.page(doc),c.bridge.pcb_of(doc)
    parents=[{c.children(g,i).get("Designator"):i for i,_ in items(g,"COMPONENT")} for g in (sch,pcb)]
    parts={k:v for k,v in c.attrs(pcb).items() if k.startswith("J")}
    footprints={a["Footprint"] for _,a in parts.values()}
    check(len(footprints)==1 and all(a["Supplier"]=="UNBOUND" for _,a in parts.values()),"HEADER_SOURCE")
    fid=b.digest(PROFILE)
    foot=doc["FOOTPRINT",fid]=doc.pop(("FOOTPRINT",footprints.pop()))
    pattern(foot,True)
    items(foot,"META")[0][1]["title"]=PROFILE
    for _,p in items(foot,"PAD"):
        p.update(centerX=b.mil(LAND[p["num"]][0]))
        p["defaultPad"].update(width=b.mil(2.90),height=b.mil(1.02))
    pattern(foot)
    for ref,(comp,fields) in parts.items():
        check(comp["angle"]==0 and comp["layerId"]==1,"HEADER_SIDE")
        for num,(x,y) in OLD.items():
            hits=0
            for _,line in items(pcb,"LINE"):
                for end in ("start","end"):
                    if (abs(line[end+"X"]-comp["x"]-b.mil(x))<.0001 and
                        abs(line[end+"Y"]-comp["y"]-b.mil(y))<.0001):
                        check(line["netName"]==pins[ref+"."+num] and line["layerId"]==1,"HEADER_TRACK")
                        line[end+"X"]=round(comp["x"]+b.mil(LAND[num][0]),7)
                        hits+=1
            check(hits,"HEADER_ENDPOINT")
        name="CP42_"+ref+"_"+CODE
        did,sid=b.digest("device/"+name),b.digest("symbol/"+name)
        device=doc["DEVICE",did]=doc.pop(("DEVICE",fields["Device"]))
        meta=items(device,"META")[0][1]
        props=meta["attributes"]
        sym=doc["SYMBOL",sid]=doc.pop(("SYMBOL",props["Symbol"]))
        meta["title"]=items(sym,"META")[0][1]["title"]=name
        props.update(Symbol=sid,Footprint=fid,Name=name,Value=MODEL,Supplier=CODE)
        props["Origin Footprint"]=PROFILE
        for _,a in items(sym,"ATTR"):
            if a["key"] in ("Name","Value"):a["value"]=props[a["key"]]
        values=dict(props,Device=did,Designator=ref)
        for group,index in zip((sch,pcb),parents):
            for _,a in items(group,"ATTR"):
                if a["parentId"]==index[ref] and a["key"] in values:
                    if group is sch and a["key"]=="Footprint":continue
                    a["value"]=values[a["key"]]
    for group in b.rc_sheet.frame(doc)[:2]:
        group["Rev"]["value"]="S42"
    b.rc_sheet.frame(doc)[2]["Rev"]=" S42"
    for _,t in items(sch,"TEXT"):
        if t["value"].startswith("COSTPILOT"):t["value"]=t["value"].replace("S33","S42")


def inspect(doc,rows,pins):
    import mixed31 as m
    pc=m.c.bridge.pcb_of(doc)
    parts=m.c.attrs(pc)
    sites=[]
    for row in rows:
        ref=row["ref"]
        if not ref.startswith("J"):continue
        comp,fields=parts[ref]
        check(row["model"]==MODEL and row["supplier"]==CODE and comp["angle"]==0 and
              comp["layerId"]==1 and pins[ref+".2"]=="GND" and pins[ref+".1"]!="GND","HEADER_BINDING")
        pattern(doc["FOOTPRINT",fields["Footprint"]])
        for num,(x,y) in LAND.items():
            check(any(l["netName"]==pins[ref+"."+num] and l["layerId"]==1
                      and abs((l[e+"X"]-comp["x"])*.0254-x)<.00001
                      and abs((l[e+"Y"]-comp["y"])*.0254-y)<.00001
                      for _,l in m.items(pc,"LINE") for e in ("start","end")),"HEADER_ENDPOINT")
        sites.append(dict(ref=ref,signal=pins[ref+".1"],returnNet=pins[ref+".2"],match=True,
                          dimensions=dict(pitch=2.54,longSide=2.90,shortSide=1.02,transverseSpan=5.80)))
    check(len(sites) in (4,6,8),"HEADER_COUNT")
    return dict(sites=sites,mpn=MODEL,code=CODE,drawing=DRAWING,listing=SOURCE,
                binding="CAD_PROFILE",compatibleDimensions=True,pinOrder="TOP_1_LEFT_UP_2_RIGHT_DOWN",
                mechanicalFit="UNVERIFIED",landLength="DERIVED_FROM_SPAN",nativeRequired=True)


def respond(body):
    """Bind only by explicit migration. Rebuild from the checked source on confirmation."""
    import mixed31 as m
    from studio import fail
    from core_tools import result
    from supply38 import digest
    if set(body) not in ({"op","archive"},{"op","archive","confirm"}):
        return fail("FIELDS")
    try:
        before=m.recover(body["archive"])
    except Exception:
        return fail("UNSUPPORTED_IMPORT")
    try:
        check("header" not in before["spec"] and before["connectors"]["compatibleDimensions"],"SOURCE")
        spec=dict(before["spec"],header=CODE)
        after=m.generate(spec)
        check(after["native"]["status"]=="PENDING" and m.contract(spec)==m.contract(before["spec"]),"NETS")
        check(after["rows"]==[dict(v,model=MODEL,supplier=CODE) if v["ref"].startswith("J") else v
                              for v in before["rows"]],"BOM")
        check(after["counts"]==before["counts"] and after["geometry"]!=before["geometry"],"LAYOUT")
        report=dict(previousSHA256=before["sha256"],currentSHA256=after["sha256"],
                    previous=before["file"],current=after["file"],header=after["connectors"],
                    oldSites=before["connectors"]["sites"],originBefore=before["origin"],
                    originAfter=after["origin"],nets=after["counts"]["nets"],scope="CAD_ONLY",
                    allowPurchase=False,release=False,verifiedSavings=None)
        ticket=digest(report)
        if "confirm" not in body:
            return result("PREVIEW",report=report,ticket=ticket)
        if body["confirm"]!=ticket:return fail("STALE")
        check(m.recover(after["archive"])==after,"ROUNDTRIP")
        return result("GENERATED",project=after,receipt=report)
    except Exception:
        return fail("HEADER_BLOCKED")
