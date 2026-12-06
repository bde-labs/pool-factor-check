from datetime import date
from decimal import Decimal
from typing import Any, Dict, List

from .model import Finding

CUTOFF = date(2003, 7, 1)


def bps(value: Decimal) -> str:
    return format(value.normalize(), "f")


def check_coupons(name: str, pool: Dict[str, Any]) -> List[Finding]:
    program, loans, pt = pool["program"], pool["loans"], pool["pass_through"]
    out: List[Finding] = []
    if program == "other":
        return [Finding(name, "coupon-window", "info", "window not configured for program other")]
    if program == "fannie_fixed":
        for loan in loans:
            spread = (loan["rate"] - pt) * 100
            if not Decimal(25) <= spread <= Decimal("112.5"):
                out.append(Finding(name, "coupon-window", "error", "loan %s note rate is %s bps above the pass-through rate; the window is 25 to 112.5" % (loan["id"], bps(spread))))
            if not Decimal(25) <= loan["sfee"] <= Decimal(50):
                out.append(Finding(name, "coupon-window", "error", "loan %s servicing fee is %s bps; the window is 25 to 50" % (loan["id"], bps(loan["sfee"]))))
            if spread != loan["gfee"] + loan["sfee"]:
                out.append(Finding(name, "coupon-window", "error", "loan %s note rate is %s bps above the pass-through rate but guaranty plus servicing is %s" % (
                    loan["id"], bps(spread), bps(loan["gfee"] + loan["sfee"]))))
    elif program == "ginnie_i":
        for loan in loans:
            spread = (loan["rate"] - pt) * 100
            if spread != 50:
                out.append(Finding(name, "coupon-window", "error", "loan %s note rate is %s bps above the certificate rate; Ginnie Mae I requires exactly 50" % (loan["id"], bps(spread))))
    else:
        high = max(loan["rate"] for loan in loans)
        low = min(loan["rate"] for loan in loans)
        lo, hi = (25, 75) if pool["issue"] >= CUTOFF else (50, 100)
        gap = (high - pt) * 100
        if not Decimal(lo) <= gap <= Decimal(hi):
            out.append(Finding(name, "coupon-window", "error", "the highest loan rate is %s bps above the certificate rate; the window is %d to %d" % (bps(gap), lo, hi)))
        if (high - low) * 100 > 100:
            out.append(Finding(name, "coupon-window", "error", "loan rates span %s bps; Ginnie Mae II allows at most 100" % bps((high - low) * 100)))
    out.insert(0, Finding(name, "coupon-window", "info", "program %s: %d loans against pass-through rate %s" % (program, len(loans), pt)))
    return out
