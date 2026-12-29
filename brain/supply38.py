"""Offline quotes. A book belongs to one supplier, currency, date and set of terms."""
import csv
import hashlib
import io
import json
import re

from core_tools import check
from providers import strict
import catalog37
import connector35
import market32

HEADER = "vendor,date,terms,currency,taxIncluded,code,model,stockSnapshot,moq,multiple,threshold,unit10000,evidenceSHA256".split(",")


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def template(project):
    rows = catalog37.rows(project,True)
    codes = [s["code"] for group in rows for s in group["choices"]]
    data = connector35.template(project)
    data["offers"] = {k: dict(model=market32.MODELS[k], stockSnapshot=None, moq=None,
                              multiple=None, tiers=[[None,None]], evidenceSHA256="") for k in codes}
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(HEADER)
    for code in codes:
        writer.writerow(["","","","CNY","",code,market32.MODELS[code]]+[""]*6)
    return dict(json=data,csv=output.getvalue())


def number(value):
    check(re.fullmatch(r"0|[1-9][0-9]{0,8}",value), "INTEGER")
    return int(value)


def csv_book(text):
    rows = csv.reader(io.StringIO(text,newline=""),strict=True)
    check(next(rows)==HEADER, "CSV_HEADER")
    book = None
    for values in rows:
        check(len(values)==len(HEADER), "CSV_WIDTH")
        v = dict(zip(HEADER,values))
        check(v["taxIncluded"]=="true", "TAX")
        header = dict(vendor=v["vendor"],date=v["date"],terms=v["terms"],currency=v["currency"],taxIncluded=True)
        if book is None:
            book = dict(header,offers={})
        check(all(book[k]==a for k,a in header.items()), "MIXED_TERMS")
        meta = dict(model=v["model"],evidenceSHA256=v["evidenceSHA256"],
                    **{k:number(v[k]) for k in ("stockSnapshot","moq","multiple")})
        line = book["offers"].setdefault(v["code"],dict(meta,tiers=[]))
        check(all(line[k]==a for k,a in meta.items()), "OFFER_CHANGED")
        line["tiers"].append([number(v["threshold"]),number(v["unit10000"])])
    check(book is not None,"CSV_EMPTY")
    return book


def read(files,project,expanded=False):
    check(type(files) is list and len(files)<=4, "FILES")
    if not files:
        prices = catalog37.prices(expanded or catalog37.origin.expanded(project["spec"]), "header" in project["spec"])
        return [dict(vendor="LCSC",source="LCSC_PUBLIC_CACHE",currency="USD",date=None,
                     terms="MIXED_SNAPSHOT_DATES_TAX_UNKNOWN",code=None,prices=prices,
                     bookSHA256=digest(prices),inputSHA256=None,connectorReview=None)]
    books = []
    seen = set()
    for file in files:
        check(type(file) is dict and set(file)=={"format","text"} and file["format"] in ("csv","json")
              and type(file["text"]) is str and 0<len(file["text"].encode())<=48000, "FILE")
        raw = file["text"].removeprefix("\ufeff")
        data = csv_book(raw) if file["format"]=="csv" else strict(raw)
        check(type(data) is dict, "FORMAT")
        prices,code = connector35.validate_book(data,[project])
        for k in ("vendor","terms"):
            check(data[k].strip()==data[k] and data[k].isprintable(), "HEADER")
        key = data["vendor"].casefold()
        check(key not in seen, "DUP_VENDOR")
        seen.add(key)
        if books:
            check((data["date"],data["terms"],code)==
                  (books[0]["date"],books[0]["terms"],books[0]["code"]), "TERMS")
        books.append(dict(vendor=data["vendor"],date=data["date"],terms=data["terms"],code=code,
                          prices=prices,bookSHA256=digest(data),currency="CNY",source="USER_UNVERIFIED",
                          inputSHA256=hashlib.sha256(file["text"].encode()).hexdigest(),
                          connectorReview=data.get("connector")))
    return books
