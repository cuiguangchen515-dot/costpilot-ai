"""Fixed, source-linked 0603 comparison groups. Pricing candidates, not fit guarantees."""
from core_tools import check
import origin39 as origin

EXTRA = {**origin.PARTS,
    "K": ("10n", "CC0603KRX7R8BB103", "C327204"),
    "P": ("270", "RC0603FR-07270RL", "C137754"),
}
GROUPS = {
    "10k": ("C98220", "C25804"),
    "10n": ("C285099", "C327204"),
    "270": ("C22966", "C137754"),
    "RED": ("C2286",),
}
BRANDS = {**origin.BRANDS,"C98220":"YAGEO", "C25804":"UNI-ROYAL", "C285099":"FH", "C327204":"YAGEO",
          "C22966":"UNI-ROYAL", "C137754":"YAGEO", "C2286":"KENTO"}
RATINGS = {"10k":"10 kΩ · ±1% · 100 mW", "270":"270 Ω · ±1% · 100 mW",
           "10n":"10 nF · ±10% · X7R · 25 V", "RED":"红色 LED · 固定型号"}
# LCSC public listing captures accessed 2026-12-26. Prices in ten-thousandths of a USD per piece.
PRICES = {
    "C327204": ("Others_YAGEO-CC0603KRX7R8BB103_C327204.html", "3 months", 406700,
                [(100,62),(1000,51),(4000,46),(8000,42),(48000,39),(100000,37)]),
    "C137754": ("C137754.html?is_substitute=1&original_product_code=C144612&original_unit_price=0.0033",
                "2 months", 187400, [(100,37),(1000,31),(5000,28),(10000,26),(50000,24)]),
}


def prices(expanded=False,header=False):
    import market32
    out = market32.catalog()
    for code,(path,age,stock,tiers) in PRICES.items():
        out[code] = dict(model=market32.MODELS[code],url="https://www.lcsc.com/product-detail/"+path,
                         lookupDate="2026-12-26",approxCacheAge=age,stockSnapshot=stock,
                         moq=100,multiple=100,tiers=tiers)
    if header:out[origin.header40.CODE]=origin.header40.offer()
    return origin.extend(out) if expanded else out


def rows(project,expanded=False):
    expanded=expanded or origin.expanded(project["spec"])
    catalog = prices(expanded)
    out = []
    for value,codes in GROUPS.items():
        if expanded:codes=codes+origin.EXTRA.get(value,())
        refs = [r for r in project["rows"] if r["value"] == value]
        if not refs:
            continue
        current = refs[0]["supplier"]
        check(current in codes and all(r["supplier"] == current and r["model"] == catalog[current]["model"]
                                      for r in refs), "UNEXPECTED_PART")
        out.append(dict(value=value, rating=RATINGS[value], package="0603", current=current,
                        refs=sorted(r["ref"] for r in refs),
                        choices=[dict(code=k,**origin.identity(k),**catalog[k]) for k in codes]))
    check(sum(len(g["refs"]) for g in out)+len(project["connectors"]["sites"]) == len(project["rows"]), "BOM")
    if "header" in project["spec"]:
        h=origin.header40
        refs=sorted(r["ref"] for r in project["rows"] if r["supplier"]==h.CODE)
        check(refs==sorted(s["ref"] for s in project["connectors"]["sites"]),"HEADER_SCOPE")
        out.append(dict(value="1x02",rating="排针 · 1×2 立贴 · 2.54 mm",package="SMD",
                        current=h.CODE,refs=refs,choices=[dict(code=h.CODE,**origin.identity(h.CODE),**h.offer())]))
    return out


def carry(old, spec):
    # Natural-language channel edits must not silently discard the user's selected parts.
    result = dict(spec)
    if old and "header" in old:result["header"]=old["header"]
    for key,mask in (("cap","FT"),("limit","L")):
        if old and key in old and set(mask).intersection(spec["lanes"]):
            result[key] = old[key]
    return result
