"""Financial rules. Pure functions, unit-tested.

Rules (all pending customer confirmation of accounting treatment, see README):
* net sales            = sum(Taxable Amount) including negative return lines
* gross profit         = sum(Taxable Amount - Cost) over lines that HAVE a recorded cost ("corresponding sales")
* gross margin %       = total profit / total corresponding sales * 100  (never an average of row percentages)
* cost data incomplete = recorded-cost sales are below the configured share of net sales  -> hide profit / margin
Nothing is estimated or filled in.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

ZERO = Decimal("0")


def to_decimal(value: Any) -> Decimal | None:
    """Parse a numeric value, ignoring text grouping commas; return None for booleans or parse failures."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    try:
        text = repr(value) if isinstance(value, float) else str(value).strip().replace(",", "")
        return Decimal(text)
    except Exception:
        return None


def money(value: Any) -> float | None:
    """Return a float rounded half-up to cents, or None if the value cannot be parsed."""
    d = to_decimal(value)
    return None if d is None else float(d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def cost_status_for(cost: Decimal) -> str:
    """'present' when a non-zero cost was supplied. This is NOT an accounting verification."""
    return "present" if cost != 0 else "missing"


def margin_pct(profit: Decimal | None, sales: Decimal | None) -> Decimal | None:
    """Express profit as a percentage of sales; missing inputs or zero sales yield None."""
    if profit is None or sales is None or sales == 0:
        return None
    return profit / sales * 100


def coverage_pct(costed_sales: Decimal | None, total_sales: Decimal | None) -> Decimal | None:
    """Clamp recorded-cost sales coverage to 0–100%; missing inputs or nonpositive total sales yield None."""
    if costed_sales is None or total_sales is None or total_sales <= 0:
        return None
    return max(ZERO, min(Decimal(100), costed_sales / total_sales * 100))


def cost_data_status(costed_sales: Decimal | None, total_sales: Decimal | None, threshold: float) -> str:
    """Return 'ok' only for positive coverage meeting the fractional threshold."""
    cov = coverage_pct(costed_sales, total_sales)
    if cov is None or cov <= 0:
        return "incomplete"
    return "ok" if cov >= Decimal(str(threshold)) * 100 else "incomplete"


def pct_change(current: Decimal, previous: Decimal) -> float | None:
    """Return percentage change against the absolute prior value to two places, or None for a zero baseline."""
    if previous == 0:
        return None
    return float(((current - previous) / abs(previous) * 100).quantize(Decimal("0.01")))
