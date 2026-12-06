from decimal import Decimal
from typing import Any, Dict, List

from .formulas import ONE, cpr_of, scheduled_ratio, smm_of
from .model import Finding, compare, rnd, show


def weighted(loans: List[Dict[str, Any]], key: str) -> Decimal:
    total = sum(loan["upb"] for loan in loans)
    if total == 0:
        return Decimal(0)
    return sum((Decimal(loan["upb"]) * Decimal(loan[key]) for loan in loans), Decimal(0)) / Decimal(total)


def check_averages(name: str, pool: Dict[str, Any]) -> List[Finding]:
    out: List[Finding] = []
    loans = pool["loans"]
    last = pool["months"][-1]
    wac, wam, wala = weighted(loans, "rate"), weighted(loans, "term"), weighted(loans, "age")
    out.append(Finding(name, "pool-averages", "info", "balance-weighted WAC %s, WAM %s, WALA %s over %d loans as of %s" % (
        show(wac, 3), rnd(wam, 0), rnd(wala, 0), len(loans), last["period"])))
    total = sum(loan["upb"] for loan in loans)
    if total != last["end_upb"]:
        out.append(Finding(name, "pool-averages", "warning", "loan balances sum to %d but end_upb for %s is %d" % (total, last["period"], last["end_upb"])))
    stated = last["stated"]
    compare(out, name, "pool-averages", "wac", stated.get("wac"), wac)
    compare(out, name, "pool-averages", "wam", stated.get("wam"), wam, 0)
    compare(out, name, "pool-averages", "wala", stated.get("wala"), wala, 0)
    agg = pool["aggregate"]
    if agg is not None:
        out.extend(check_aggregate(name, agg))
    return out


def check_aggregate(name: str, agg: Dict[str, Any]) -> List[Finding]:
    out: List[Finding] = []
    scheduled = Decimal(0)
    actual = Decimal(0)
    for pool in agg["pools"]:
        last = pool["months"][-1]
        scheduled += Decimal(last["begin_upb"]) * scheduled_ratio(last["wac"], last["wam"], pool["term"])
        actual += Decimal(last["end_upb"])
    smm = smm_of(scheduled, actual)
    period = agg["pools"][0]["months"][-1]["period"]
    if smm is None:
        out.append(Finding(name, "pool-averages", "info", "aggregate speed for %s is not defined: the scheduled balance is zero" % period))
        return out
    cpr = cpr_of(smm)
    out.append(Finding(name, "pool-averages", "info", "aggregate SMM %s%% and CPR %s%% for %s from %d pools (balances summed, not speeds averaged)" % (
        show(smm * 100, 6), show(cpr * 100, 4), period, len(agg["pools"]))))
    stated = agg["stated"]
    compare(out, name, "pool-averages", "aggregate smm", stated["smm"], smm * 100)
    compare(out, name, "pool-averages", "aggregate cpr", stated["cpr"], cpr * 100)
    if stated["psa_method"] == "weighted_psa":
        out.append(Finding(name, "pool-averages", "error", "an aggregate PSA must be computed from summed balances, not as a weighted average of pool PSA speeds"))
    return out
