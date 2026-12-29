"""Inspect actual J pads and nets. A user quote can map SKUs only in a pricing copy."""
from copy import deepcopy
from datetime import date
import re

from core_tools import check
import materials99
import market32

MPN = "M20-8770242"


def inspect(doc, rows, pins):
    sites = []
    for row in rows:
        ref = row["ref"]
        if not ref.startswith("J"):
            continue
        candidate = materials99.connector(doc, ref)
        fit = candidate["fit"] if candidate and candidate["mpn"] == MPN else None
        sites.append(dict(ref=ref, signal=pins[ref+".1"], returnNet=pins[ref+".2"],
                          dimensions=fit["designMm"] if fit else None,
                          match=bool(fit and fit["dimensionMatch"] and row["supplier"] == "UNBOUND")))
    return dict(mpn=MPN, drawing=materials99.HARWIN, sites=sites,
                compatibleDimensions=bool(sites) and all(s["match"] for s in sites),
                pinOrder="UNVERIFIED", mechanicalFit="UNVERIFIED", binding="UNBOUND")


def template(project):
    # Blank cells are intentional. A template must never be accepted as a quote.
    def line(model):
        return dict(model=model, evidenceSHA256="", stockSnapshot=None, moq=None,
                    multiple=None, tiers=[[None, None]])
    codes = {r["supplier"] for r in project["rows"]} - {"UNBOUND"}
    codes.update(["C25804", "C98220"])
    raw = dict(currency="CNY", taxIncluded=False, date="", vendor="", terms="",
                offers={k: line(market32.MODELS[k]) for k in sorted(codes)},
                connector=dict(manufacturer="Harwin", mpn=MPN, code="", reviewSHA256="",
                               refs=sorted(s["ref"] for s in project["connectors"]["sites"]),
                               pinOrderChecked=False, mechanicalChecked=False, offer=line(MPN)))
    if "header" in project["spec"]:raw.pop("connector")
    return raw


def validate_book(source, projects):
    installed=any("header" in p["spec"] for p in projects)
    if source is None:
        if any(len(p['spec'])>2 or p['spec']['family'] in ('H','F') for p in projects):
            from catalog37 import prices
            return prices(True,installed), None
        return market32.catalog(), None
    check(type(source) is dict, "BOOK")
    book = dict(source)
    binding = book.pop("connector", None)
    offers = dict(market32.book(book))
    check(date.fromisoformat(book["date"]) <= date.today(), "DATE")
    if "connector" not in source:
        return offers, None
    check(not installed,"CONNECTOR")
    check(type(binding) is dict and set(binding) == set(template(projects[0])["connector"]), "CONNECTOR")
    code = binding["code"]
    check(binding["manufacturer"] == "Harwin" and binding["mpn"] == MPN and
          type(code) is str and re.fullmatch(r"C[1-9][0-9]{1,11}", code) and code not in market32.MODELS and
          binding["pinOrderChecked"] is True and binding["mechanicalChecked"] is True and
          re.fullmatch("[a-f0-9]{64}", binding["reviewSHA256"]), "CONNECTOR")
    for project in projects:
        group = project["connectors"]
        refs = sorted(s["ref"] for s in group["sites"])
        check(group["compatibleDimensions"] and refs == sorted(binding["refs"]) and
              refs == sorted(r["ref"] for r in project["rows"] if r["supplier"] == "UNBOUND"),
              "SCOPE")
    offers[code] = binding["offer"]
    market32.book(dict(book, offers=offers), models={**market32.MODELS, code: MPN})
    return offers, code


def priced(project, count, offers, code):
    models = dict(market32.MODELS)
    if code:
        models[code] = MPN
        rows = deepcopy(project["rows"])
        for r in rows:
            if r["supplier"] == "UNBOUND":
                r.update(supplier=code, model=MPN)
        project = dict(project, rows=rows)
    total = market32.subtotal(project, count, offers, models=models)
    total["scenarioBOM"] = None if total["missing"] else total["pricedSubtotal"]
    return total
