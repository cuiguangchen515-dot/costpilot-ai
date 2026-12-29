"""Brand origin for the mixed-board picker. Never infer a factory or purchasing channel."""
from core_tools import check
import header40

MODES = ("cost", "domestic", "strict", "reliability")
PARTS = {
    "H": ("10k","RS-03K1002FT","C115324"),
    "F": ("10k","FRC0603F1002TS","C2906982"),
    "G": ("270","RS-03K2700FT","C286581"),
}
EXTRA = {"10k":("C115324","C2906982"),"270":("C286581",)}
BRANDS = {header40.CODE:"DEALON","C115324":"FH","C2906982":"FOJAN","C286581":"FH"}
FAMILIES = {"C98220":"Y","C25804":"U","C115324":"H","C2906982":"F"}
LIMIT = {"C137754":"P","C286581":"G"}
REGISTRY = {
    "DEALON": ("MAINLAND","德艺隆",header40.BRAND),
    "FH": ("MAINLAND","风华高科","https://www.fhcomp.com/zh-cn/history/"),
    "FOJAN": ("MAINLAND","富捷","https://www.fojan.cn/AboutStd.html"),
    "KENTO": ("MAINLAND","匡通","https://www.kento-china.com/about"),
    "YAGEO": ("TAIWAN","国巨","https://yageogroup.com/About/YAGEOGroupOverview"),
    "UNI-ROYAL": ("TAIWAN","厚声","https://www.uni-royal.cn/article.php?id=14"),
}
# Rating comparison applies to resistor choices only, never to board operating voltage.
RATINGS = {"C98220":75,"C25804":75,"C115324":50,"C2906982":75,"C22966":75,"C137754":75,"C286581":75}
# USD in 1/10000 per piece. FOJAN uses the cache's displayed discounted tiers.
LISTINGS = {
    "C115324": ("product-detail/C115324.html?is_substitute=1&original_product_code=C269684&original_unit_price=0.0030",
                "2 months",2100,[22,18,16,15,13]),
    "C2906982": ("product-detail/C2906982.html","3 months",5249400,[36,31,28,27,25]),
    "C286581": ("product-image/C286581.html?whichImg=pcb","1 month",154500,[20,15,13,12,10]),
}


def expanded(spec):
    return "header" in spec or spec["family"] in ("H","F") or spec.get("limit")=="C286581"


def extend(prices):
    import market32
    for k,(url,age,stock,units) in LISTINGS.items():
        prices[k]=dict(model=market32.MODELS[k],url="https://www.lcsc.com/"+url,
                       lookupDate="2026-12-26",approxCacheAge=age,stockSnapshot=stock,
                       moq=100,multiple=100,tiers=list(zip((100,1000,5000,10000,50000),units)))
    return prices


def identity(code):
    import catalog37
    brand=catalog37.BRANDS.get(code)
    region,label,source=REGISTRY.get(brand,("UNKNOWN","未核实",None))
    return dict(brand=brand,brandName=label,region=region,brandSource=source,
                resistorVoltage=RATINGS.get(code),manufacturingSite=None,purchaseChannel=None)


def census(rows):
    counts={"MAINLAND":0,"TAIWAN":0,"UNKNOWN":0}
    details={}
    for row in rows:
        code=row["supplier"]
        part=details.setdefault(code,dict(identity(code),refs=[]))
        part["refs"].append(row["ref"])
        counts[part["region"]]+=1
    total=len(rows)
    check(total and len({x["ref"] for x in rows})==total,"BOM")
    return dict(total=total,mainland=counts["MAINLAND"],taiwan=counts["TAIWAN"],unknown=counts["UNKNOWN"],
                percent=round(100*counts["MAINLAND"]/total,2),allMainland=counts["MAINLAND"]==total,
                byCode=details)


def metrics(rows, total):
    stats=census(rows)
    # Exact ratio in complete lots, limited by the least stocked known component.
    lots=sorted(l["stock"]//l["orderQty"] for l in total["lines"].values() if l.get("orderQty"))
    voltages=[RATINGS[r["supplier"]] for r in rows if r["value"] in ("10k","270")]
    verified=sum(1 for r in rows if r["value"] in ("10k","270"))
    check(voltages and len(voltages)==verified,"RATING")
    return dict(origin=stats,minResistorVoltage=min(voltages),stockLots=lots,
                voltageCheck=min(voltages)>=75,stockFloor=min(lots,default=0))


def key(row,mode):
    price=row["total"]["pricedSubtotal"]
    tie=(price,len(row["changes"]))
    if mode=="domestic":
        return (-row["origin"]["mainland"],)+tie
    if mode=="reliability":
        return (tuple(-n for n in row["stockLots"]),)+tie
    return tie


def allowed(row,mode):
    if mode=="strict" and not row["origin"]["allMainland"]:
        return False
    if mode=="reliability" and not row["voltageCheck"]:
        return False
    return row["delta"] is not None
