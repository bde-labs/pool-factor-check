import os
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from .model import PROGRAMS, InputError, decimal_of, is_int, parse_date, read_json

TOP = ("program", "issue_date", "original_face", "pass_through_rate", "original_term",
       "same_month_concentration_gt_50pct", "loans", "months", "aggregate")
LOAN = ("id", "note_rate", "guaranty_fee_bps", "servicing_fee_bps", "upb", "remaining_term", "loan_age")
MONTH = ("period", "begin_upb", "end_upb", "scheduled_principal", "unscheduled_principal", "gross_wac", "wam", "wala", "stated")
STATED_MONTH = ("factor", "smm", "cpr", "psa", "wac", "wam", "wala")
STATED_AGG = ("smm", "cpr", "psa_method")
MAX_AMOUNT = 10 ** 15


def exact(value: Any, what: str, keys: Tuple[str, ...], optional: Tuple[str, ...] = ()) -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("%s must be an object" % what)
    for key in value:
        if key not in keys:
            raise InputError("unknown key %s in %s" % (key, what))
    for key in keys:
        if key not in optional and key not in value:
            raise InputError("missing key %s in %s" % (key, what))
    return value


def whole(value: Any, what: str, low: int = 0, high: int = MAX_AMOUNT) -> int:
    if not is_int(value) or value < low or value > high:
        raise InputError("%s must be an integer from %d to %d" % (what, low, high))
    return value


def load_pool(path: str, with_aggregate: bool = True) -> Dict[str, Any]:
    raw = read_json(path)
    try:
        return build(raw, os.path.dirname(path), with_aggregate)
    except InputError as err:
        raise InputError("%s: %s" % (path, err))


def build(raw: Any, base: str, with_aggregate: bool) -> Dict[str, Any]:
    raw = exact(raw, "the file", TOP, ("aggregate",))
    if raw["program"] not in PROGRAMS:
        raise InputError("program must be one of %s" % ", ".join(PROGRAMS))
    pool: Dict[str, Any] = {"program": raw["program"], "issue": parse_date(raw["issue_date"], "issue_date")}
    pool["face"] = whole(raw["original_face"], "original_face", 1)
    pool["pass_through"] = decimal_of(raw["pass_through_rate"], "pass_through_rate")
    pool["term"] = whole(raw["original_term"], "original_term", 1, 480)
    if not isinstance(raw["same_month_concentration_gt_50pct"], bool):
        raise InputError("same_month_concentration_gt_50pct must be true or false")
    pool["concentrated"] = raw["same_month_concentration_gt_50pct"]
    pool["loans"] = loans_of(raw["loans"])
    pool["months"] = months_of(raw["months"], pool)
    pool["aggregate"] = aggregate_of(raw.get("aggregate"), base) if with_aggregate else None
    return pool


def loans_of(value: Any) -> List[Dict[str, Any]]:
    if not isinstance(value, list) or not 1 <= len(value) <= 1000:
        raise InputError("loans must be a list of 1 to 1000 entries")
    loans: List[Dict[str, Any]] = []
    for item in value:
        item = exact(item, "a loan", LOAN)
        if not isinstance(item["id"], str) or not 1 <= len(item["id"]) <= 32 or any(not 32 < ord(c) < 127 for c in item["id"]):
            raise InputError("loan id must be 1 to 32 printable ASCII characters without spaces")
        loans.append({"id": item["id"], "rate": decimal_of(item["note_rate"], "note_rate"),
                      "gfee": decimal_of(item["guaranty_fee_bps"], "guaranty_fee_bps"),
                      "sfee": decimal_of(item["servicing_fee_bps"], "servicing_fee_bps"),
                      "upb": whole(item["upb"], "upb"), "term": whole(item["remaining_term"], "remaining_term", 0, 480),
                      "age": whole(item["loan_age"], "loan_age", 0, 480)})
    return loans


def period_index(text: Any) -> int:
    if not isinstance(text, str) or len(text) != 7 or text[4] != "-" or any(c not in "0123456789" for c in text[:4] + text[5:]):
        raise InputError("period must be YYYY-MM")
    year, month = int(text[:4]), int(text[5:])
    if not 1 <= month <= 12:
        raise InputError("period must be YYYY-MM")
    return year * 12 + month - 1


def months_of(value: Any, pool: Dict[str, Any]) -> List[Dict[str, Any]]:
    if not isinstance(value, list) or not 1 <= len(value) <= 120:
        raise InputError("months must be a list of 1 to 120 entries")
    months: List[Dict[str, Any]] = []
    for item in value:
        item = exact(item, "a month", MONTH, ("stated",))
        month: Dict[str, Any] = {"period": item["period"], "index": period_index(item["period"])}
        if months and month["index"] != months[-1]["index"] + 1:
            raise InputError("months must be consecutive; %s follows %s" % (item["period"], months[-1]["period"]))
        for key in ("begin_upb", "end_upb", "scheduled_principal", "unscheduled_principal"):
            month[key] = whole(item[key], key)
        if month["end_upb"] > month["begin_upb"] or month["begin_upb"] > pool["face"]:
            raise InputError("%s: end_upb must not exceed begin_upb, and begin_upb must not exceed original_face" % item["period"])
        month["wac"] = decimal_of(item["gross_wac"], "gross_wac")
        month["wam"] = whole(item["wam"], "wam", 1, pool["term"])
        month["wala"] = whole(item["wala"], "wala", 0, 480)
        stated = item.get("stated")
        month["stated"] = {}
        if stated is not None:
            stated = exact(stated, "stated", STATED_MONTH, STATED_MONTH)
            for key, text in stated.items():
                if text is not None:
                    decimal_of(text, "stated." + key)
                    month["stated"][key] = text
        months.append(month)
    return months


def aggregate_of(value: Any, base: str) -> Optional[Dict[str, Any]]:
    if value is None:
        return None
    agg = exact(value, "aggregate", ("pools", "stated"))
    refs = agg["pools"]
    if not isinstance(refs, list) or not 1 <= len(refs) <= 20:
        raise InputError("aggregate.pools must be a list of 1 to 20 file names")
    pools: List[Dict[str, Any]] = []
    for ref in refs:
        if not isinstance(ref, str) or ref == "" or "/" in ref or ref.startswith("."):
            raise InputError("aggregate.pools entries must be plain file names in the same folder")
        pools.append(load_pool(os.path.join(base, ref), False))
    if len(set(p["months"][-1]["period"] for p in pools)) != 1:
        raise InputError("aggregate pools must end in the same month")
    stated = exact(agg["stated"], "aggregate.stated", STATED_AGG, STATED_AGG)
    for key in ("smm", "cpr"):
        if stated[key] is not None:
            decimal_of(stated[key], "aggregate.stated." + key)
    if stated["psa_method"] not in ("balance", "weighted_psa", None):
        raise InputError("aggregate.stated.psa_method must be balance, weighted_psa or null")
    return {"pools": pools, "stated": stated}
