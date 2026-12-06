from decimal import Decimal
from typing import Any, Dict, List, Optional

from .averages import check_averages
from .coupons import check_coupons
from .formulas import HUNDRED, ONE, cpr_of, psa_month, psa_of, scheduled_ratio, smm_of, base_cpr
from .model import Finding, compare, places_of, rnd, show


def check_month(name: str, pool: Dict[str, Any], month: Dict[str, Any], previous: Optional[Dict[str, Any]]) -> List[Finding]:
    out: List[Finding] = []
    where = month["period"]
    face = Decimal(pool["face"])
    f1 = Decimal(month["begin_upb"]) / face
    f2 = Decimal(month["end_upb"]) / face
    stated = month["stated"]
    if previous is not None and previous["end_upb"] != month["begin_upb"]:
        out.append(Finding(name, "factor-smm", "error", "%s begin_upb %d differs from the end_upb %d of %s" % (
            where, month["begin_upb"], previous["end_upb"], previous["period"])))
    if month["scheduled_principal"] + month["unscheduled_principal"] != month["begin_upb"] - month["end_upb"]:
        out.append(Finding(name, "factor-smm", "error", "%s scheduled %d plus unscheduled %d principal is not begin minus end %d" % (
            where, month["scheduled_principal"], month["unscheduled_principal"], month["begin_upb"] - month["end_upb"])))
    compare(out, name, "factor-smm", where + " factor", stated.get("factor"), f2, 8)
    ratio = scheduled_ratio(month["wac"], month["wam"], pool["term"])
    sched = f1 * ratio
    smm = smm_of(sched, f2)
    if smm is None:
        out.append(Finding(name, "factor-smm", "info", "%s factor %s: no balance to prepay, speeds not defined" % (where, show(f2, 8))))
        return out
    cpr = cpr_of(smm)
    smm_pct, cpr_pct = smm * HUNDRED, cpr * HUNDRED
    mon = psa_month(month["wala"], pool["concentrated"])
    psa = psa_of(cpr_pct, mon)
    out.append(Finding(name, "factor-smm", "info", "%s factor %s to %s, scheduled %s, SMM %s%%, CPR %s%%" % (
        where, show(f1, 8), show(f2, 8), show(sched, 8), show(smm_pct, 6), show(cpr_pct, 4))))
    if cpr < 0 or cpr > ONE:
        out.append(Finding(name, "factor-smm", "warning", "%s CPR %s%% is outside 0 to 100 percent" % (where, show(cpr_pct, 4))))
    compare(out, name, "factor-smm", where + " smm", stated.get("smm"), smm_pct)
    mislabel = stated.get("cpr") is not None and Decimal(stated["cpr"]) == rnd(smm_pct, places_of(stated["cpr"])) and rnd(cpr_pct, places_of(stated["cpr"])) != rnd(smm_pct, places_of(stated["cpr"]))
    if mislabel:
        out.append(Finding(name, "factor-smm", "error", "%s stated cpr %s is the monthly SMM; CPR is the annualized rate %s" % (where, stated["cpr"], show(cpr_pct, places_of(stated["cpr"])))))
    else:
        compare(out, name, "factor-smm", where + " cpr", stated.get("cpr"), cpr_pct)
    out.append(Finding(name, "psa-speed", "info", "%s PSA %s at MONTH %d (base CPR %s%%)" % (where, show(psa, 2), mon, base_cpr(mon))))
    compare(out, name, "psa-speed", where + " psa", stated.get("psa"), psa)
    return out


def audit(name: str, pool: Dict[str, Any]) -> List[Finding]:
    out: List[Finding] = []
    previous: Optional[Dict[str, Any]] = None
    for month in pool["months"]:
        out.extend(check_month(name, pool, month, previous))
        previous = month
    out.extend(check_averages(name, pool))
    out.extend(check_coupons(name, pool))
    return out
