from decimal import Decimal
from typing import Optional

ONE = Decimal(1)
HUNDRED = Decimal(100)


def balance_factor(rate_pct: Decimal, remaining: int, original_term: int) -> Decimal:
    """Scheduled balance per unit of original balance for a level-payment loan: (1 - v^remaining) / (1 - v^term)."""
    if rate_pct == 0:
        return Decimal(remaining) / Decimal(original_term)
    v = ONE / (ONE + rate_pct / Decimal(1200))
    return (ONE - v ** remaining) / (ONE - v ** original_term)


def scheduled_ratio(rate_pct: Decimal, remaining: int, original_term: int) -> Decimal:
    """BAL2 / BAL1: the share of the beginning balance left after the scheduled payment of one month."""
    return balance_factor(rate_pct, remaining - 1, original_term) / balance_factor(rate_pct, remaining, original_term)


def smm_of(scheduled: Decimal, actual: Decimal) -> Optional[Decimal]:
    """Single monthly mortality: the share of the scheduled balance that prepaid, or None when it is zero."""
    return None if scheduled == 0 else (scheduled - actual) / scheduled


def cpr_of(smm: Decimal) -> Decimal:
    return ONE - (ONE - smm) ** 12


def psa_month(age: int, concentrated: bool) -> int:
    """MONTH for the PSA base curve: age + 1, at least 1, and 1 for the first two months of a concentrated pool."""
    month = max(1, age + 1)
    return 1 if concentrated and month <= 2 else month


def base_cpr(month: int) -> Decimal:
    """CPR (as a percent) at 100 PSA: 0.2 per month of age up to month 30, then 6.0."""
    return min(Decimal("0.2") * max(1, min(month, 30)), HUNDRED)


def psa_of(cpr_pct: Decimal, month: int) -> Decimal:
    return HUNDRED * cpr_pct / base_cpr(month)
