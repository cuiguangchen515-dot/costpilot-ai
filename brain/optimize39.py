"""Exhaustive per-supplier comparisons within an approved nominal group. No order submission."""
from itertools import product
from core_tools import check, result
import origin39 as origin
import connector35
import mixed31 as m
import review36
import supply38


def scenarios(project,mode=None):
    groups = project["selectionParts" if mode else "library37"]
    for selected in product(*(g["choices"] for g in groups)):
        picks = {g["value"]:s for g,s in zip(groups,selected)}
        changes = [dict(value=g["value"],refs=g["refs"],old=g["current"],new=s["code"])
                   for g,s in zip(groups,selected) if g["current"]!=s["code"]]
        spec = dict(lanes=project["spec"]["lanes"],family=origin.FAMILIES[picks["10k"]["code"]])
        if "header" in project["spec"]:spec["header"]=project["spec"]["header"]
        if picks.get("10n",{}).get("code")=="C327204":
            spec["cap"]="C327204"
        if picks.get("270",{}).get("code") in origin.LIMIT:
            spec["limit"]=picks["270"]["code"]
        rows = [dict(row, model=picks[row["value"]]["model"], supplier=picks[row["value"]]["code"])
                if row["value"] in picks else row for row in project["rows"]]
        yield dict(spec=spec,rows=rows,changes=changes,file=m.title(spec)+".epro2",
                   sha256=None if changes else project["sha256"])


def compare(project, scenarios_list, count, book, mode=None):
    def price(obj):
        total = connector35.priced(obj,count,book["prices"],book["code"])
        for code,line in total["lines"].items():
            item = book["prices"].get(code)
            if item:
                line.update(stock=item["stockSnapshot"],moq=item["moq"],multiple=item["multiple"])
        return total
    baseline = price(project)
    candidates = []
    for s in scenarios_list:
        costs = price(s)
        diff = review36.delta(baseline,costs)
        item=dict(spec=s["spec"],changes=s["changes"],total=costs,delta=diff)
        if mode:
            item.update(origin.metrics(s["rows"],costs))
            item["eligible"]=origin.allowed(item,mode)
            if mode=="strict" and not item["origin"]["allMainland"]:
                continue
        candidates.append(item)
    # Never present a missing or short-stock group as a zero-price alternative.
    valid = [v for v in candidates if origin.allowed(v,mode)]
    winner = min(valid,key=lambda v:origin.key(v,mode)) if valid else None
    if mode=="strict" and not candidates:
        decision="ORIGIN_BLOCKED"
    elif winner and winner["changes"]:
        decision = "PREVIEW"
    elif not valid:
        decision = "BASELINE_GAP"
    elif len(valid)<len(candidates):
        decision = "LIMITED"
    else:
        decision = "KEEP"
    if mode=="strict" and candidates and not valid:
        decision="NO_STOCK_OR_PRICE"
    return dict(book=book,baseline=baseline,candidates=candidates,eligible=len(valid),
                winner=winner,decision=decision)


def plan(project,count,files,mode=None):
    check(mode is None or mode in origin.MODES,"MODE")
    check(type(count) is int and 1<=count<=10000,"COUNT")
    try:
        books=supply38.read(files,project,mode is not None)
    except Exception as exc:
        raise ValueError("SUPPLY_BOOK") from exc
    options=list(scenarios(project,mode))
    rows=[compare(project,options,count,book,mode) for book in books]
    # Do not mix lines across suppliers. Prefer an unchanged BOM when two prices tie.
    valid=[r for r in rows if r["winner"]]
    ranked=sorted(valid,key=lambda r:(origin.key(r["winner"],mode),r["book"]["vendor"]))
    policy=dict(mode=mode,origin=project["origin"]) if mode else {}
    return dict(**policy,boards=count,openedSHA256=project["sha256"],currency=books[0]["currency"],
                unitScale=10000,books=rows,ranking=[r["book"]["vendor"] for r in ranked],
                fullBOM=bool(ranked and ranked[0]["winner"]["total"]["scenarioBOM"] is not None),
                scope="COMPONENTS_ONLY",verifiedSavings=None,release=False,allowPurchase=False,
                status="INCOMPLETE",source=books[0]["source"])


def apply(project,report,vendor):
    row=next((r for r in report["books"] if r["book"]["vendor"]==vendor),None)
    check(row and row["decision"]=="PREVIEW","NO_IMPROVEMENT")
    winner=row["winner"]
    other=m.generate(winner["spec"])
    check(all(project[k]==other[k] for k in ("geometry","diagram","connectors","counts")),"GEOMETRY")
    check(m.contract(project["spec"])[0]==m.contract(other["spec"])[0],"NETS")
    expected=next(s for s in scenarios(project,report.get("mode")) if s["spec"]==other["spec"])
    check(other["rows"]==expected["rows"],"BOM")
    check(m.recover(other["archive"])==other,"ROUNDTRIP")
    verified=compare(other,list(scenarios(other)),report["boards"],row["book"])
    check(verified["baseline"]==dict(winner["total"],sha256=other["sha256"]),"PRICE_DRIFT")
    policy={}
    if report.get("mode"):
        check(other["origin"]==winner["origin"],"BOM")
        policy=dict(mode=report["mode"],originBefore=project["origin"],originAfter=other["origin"])
    return result("GENERATED",project=other,receipt=dict(**policy,previousSHA256=project["sha256"],
                  currentSHA256=other["sha256"],vendor=vendor,bookSHA256=row["book"]["bookSHA256"],
                  changes=winner["changes"],boards=report["boards"],currency=report["currency"],
                  baseline=row["baseline"],current=verified["baseline"],referenceDelta=winner["delta"],
                  verifiedSavings=None,release=False,allowPurchase=False))


def respond(body):
    from studio import fail
    fields={"op","archive","count","files"}
    if "mode" in body:
        if body["mode"] not in origin.MODES:return fail("MODE")
        fields.add("mode")
    if set(body) not in (fields, fields|{"confirm","vendor"}):
        return fail("FIELDS")
    try:
        project=m.recover(body["archive"])
    except Exception:
        return fail("UNSUPPORTED_IMPORT")
    try:
        report=plan(project,body["count"],body["files"],body.get("mode"))
        ticket=supply38.digest(report)
        if "confirm" not in body:
            return result("COMPARED",report=report,ticket=ticket)
        check(ticket==body["confirm"],"PRICE_DRIFT")
        return apply(project,report,body["vendor"])
    except Exception as exc:
        return fail(str(exc) if str(exc) in ("COUNT","SUPPLY_BOOK","PRICE_DRIFT","NO_IMPROVEMENT")
                    else "COMPARISON_BLOCKED")
