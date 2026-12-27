"""Scenario comparison only. Re-read the active files, never trust client-supplied BOMs."""
import hashlib
import json
import connector35
import mixed31 as m
from core_tools import check, result
from providers import strict


def delta(a, b):
    # A common unquoted connector group cancels only in the partial subtotal.
    if a["missing"] == b["missing"] == {} or (
        a["missing"] == b["missing"] == {"UNBOUND": "UNBOUND"} and
        a["lines"]["UNBOUND"]["refs"] == b["lines"]["UNBOUND"]["refs"]
    ):
        return b["pricedSubtotal"] - a["pricedSubtotal"]
    return None


def options(current, count, prices, code, base):
    family = "U" if current["spec"]["family"] == "Y" else "Y"
    other = m.generate(dict(current["spec"], family=family))
    check(all(current[k] == other[k] for k in ("geometry", "diagram", "connectors")), "GEOMETRY")
    refs = sorted(x["ref"] for x in current["rows"] if x["value"] == "10k")
    rows = {x["ref"]: x for x in other["rows"]}
    check(len(rows) == len(current["rows"]) and refs and
          sorted(x["ref"] for x in current["rows"] if x != rows[x["ref"]]) == refs, "SUBSTITUTION")
    alternative = connector35.priced(other, count, prices, code)
    difference = delta(base, alternative)
    decision = "PRICE_GAP" if difference is None else "PREVIEW" if difference < 0 else "KEEP"
    return dict(decision=decision, refs=refs, family=family, alternative=alternative,
                referenceDelta=difference, fromCode=m.PARTS[current["spec"]["family"]][2],
                toCode=m.PARTS[family][2], nativeStatus=other["native"]["status"],
                text=("10k电阻改用" + m.FAMILY[family]) if decision == "PREVIEW" else None)


def review(current, previous, count, raw):
    check(type(count) is int and 1 <= count <= 10000, "COUNT")
    try:
        if isinstance(raw, str):
            raw = strict(raw)
            check(type(raw) is dict, "BOOK")
        prices, code = connector35.validate_book(raw, [current] + ([previous] if previous else []))
    except Exception as exc:
        raise ValueError("BAD_QUOTE") from exc
    b = connector35.priced(current, count, prices, code)
    a = connector35.priced(previous, count, prices, code) if previous else None
    same = bool(a and current["spec"]["lanes"] == previous["spec"]["lanes"])
    difference = delta(a, b) if same else None
    book = raw if raw else prices
    digest = hashlib.sha256(json.dumps(book,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    reason = ("NO_BASELINE" if not a else "CIRCUIT_CHANGED" if not same else
              "PRICE_GAP" if difference is None else
              "USER_EVIDENCE_UNVERIFIED" if raw else "MIXED_SNAPSHOT_DATES_TAX_UNKNOWN")
    return dict(current=b, previous=a, referenceDelta=difference, reason=reason, sameCircuit=same,
                boards=count, unitScale=10000, currency="CNY" if raw else "USD",
                source="USER_UNVERIFIED" if raw else "LCSC_PUBLIC_CACHE", book=book, bookSHA256=digest,
                status="INCOMPLETE", verifiedSavings=None, allowPurchase=False, release=False,
                binding="USER_SCENARIO_ONLY" if code else current["connectors"]["binding"], native=current["native"],
                connectors=current["connectors"], option=options(current,count,prices,code,b))


def respond(body):
    from studio import fail
    try:
        if set(body) != {"op","archive","previous","count","book"}:
            return fail("FIELDS")
        current = m.recover(body["archive"])
        previous = m.recover(body["previous"]) if body["previous"] is not None else None
    except Exception:
        return fail("UNSUPPORTED_IMPORT")
    try:
        return result("REPRICED", quote=review(current,previous,body["count"],body["book"]))
    except Exception as exc:
        return fail(str(exc) if str(exc) in ("COUNT","BAD_QUOTE") else "COMPARISON_BLOCKED")
