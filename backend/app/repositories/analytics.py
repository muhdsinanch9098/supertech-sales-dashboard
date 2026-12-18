"""Aggregations over invoice lines. Numbers are computed in SQL, rules applied by domain.finance."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import case, distinct, func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain import finance
from app.models import Brand, Company, Customer, ImportBatch, InvoiceLine, Product, Salesperson
from app.domain.normalize import NO_CUSTOMER
from app.repositories.filters import LineFilters, filtered

T = InvoiceLine.taxable_amount
ZERO = Decimal(0)


def _sum_if(cond, expr=T):
    """Build a SQL sum over matching lines, with zero for empty input."""
    return func.coalesce(func.sum(case((cond, expr), else_=0)), 0)


def metric_columns() -> list:
    """Build the labeled SQL aggregates consumed by shape_metrics."""
    sale = InvoiceLine.line_type == "sale"
    costed = InvoiceLine.cost_status == "present"
    return [
        func.coalesce(func.sum(T), 0).label("net_sales"),
        _sum_if(InvoiceLine.line_type == "return").label("return_value"),
        _sum_if(sale, InvoiceLine.qty).label("units_sold"),
        func.count(distinct(case((sale, InvoiceLine.invoice_id), else_=None))).label("invoice_count"),
        func.count(distinct(case((sale & (Customer.name != NO_CUSTOMER), InvoiceLine.customer_id), else_=None))).label("active_customers"),
        func.coalesce(func.sum(case((Customer.name == NO_CUSTOMER, 1), else_=0)), 0).label("unnamed_lines"),
        _sum_if(costed).label("costed_sales"),
        _sum_if(costed, T - InvoiceLine.cost).label("costed_profit"),
        _sum_if(Customer.is_intercompany.is_(True)).label("intercompany_sales"),
        func.count(InvoiceLine.id).label("line_count"),
    ]


def shape_metrics(row: Any, settings: Settings) -> dict[str, Any]:
    """Format aggregate values and withhold profit and margin below the cost coverage threshold."""
    net = Decimal(row.net_sales or 0)
    costed_sales = Decimal(row.costed_sales or 0)
    costed_profit = Decimal(row.costed_profit or 0)
    status = finance.cost_data_status(costed_sales, net, settings.cost_coverage_min)
    ok = status == "ok"
    lines, unnamed = int(row.line_count or 0), int(row.unnamed_lines or 0)
    customer_data = "missing" if lines and unnamed == lines else ("partial" if unnamed else "available")
    margin = finance.margin_pct(costed_profit, costed_sales) if ok else None
    cov = finance.coverage_pct(costed_sales, net)
    return {
        "net_sales": finance.money(net),
        "return_value": finance.money(row.return_value or 0),
        "units_sold": float(row.units_sold or 0),
        "invoice_count": int(row.invoice_count or 0),
        "active_customers": None if customer_data == "missing" else int(row.active_customers or 0),
        "customer_data": customer_data,
        "gross_profit": finance.money(costed_profit) if ok else None,
        "gross_margin_pct": None if margin is None else float(round(margin, 2)),
        "cost_coverage_pct": None if cov is None else float(round(cov, 1)),
        "cost_data_status": status,
        "intercompany_sales": finance.money(row.intercompany_sales or 0),
        "has_data": bool(row.line_count),
    }


def company_summaries(db: Session, f: LineFilters, settings: Settings) -> list[dict[str, Any]]:
    """Return metrics and expense counts for selected complete companies, including those without matches."""
    rows = {r.code: r for r in db.execute(filtered([Company.code, *metric_columns()], f).group_by(Company.code))}
    expenses = dict(db.execute(filtered([Company.code, func.count(InvoiceLine.id)], f, default_exclude_expense=False)
                               .where(InvoiceLine.line_type == "expense").group_by(Company.code)).all())
    out = []
    q = select(Company).where(Company.detail_status == "complete").order_by(Company.id)
    for comp in db.scalars(q):
        if f.companies and comp.code not in f.companies:
            continue
        row = rows.get(comp.code)
        if row is None:
            m = {"net_sales": 0.0, "return_value": 0.0, "units_sold": 0.0, "invoice_count": 0, "active_customers": 0, "customer_data": "available", "gross_profit": None,
                 "gross_margin_pct": None, "cost_coverage_pct": None, "cost_data_status": "incomplete", "intercompany_sales": 0.0, "has_data": False}
        else:
            m = shape_metrics(row, settings)
        out.append({"code": comp.code, "name": comp.name, "detail_status": comp.detail_status, **m, "expense_lines": int(expenses.get(comp.code, 0))})
    return out


def combined_summary(db: Session, f: LineFilters, settings: Settings) -> dict[str, Any] | None:
    """Only available when ALLOW_CONSOLIDATED_TOTALS=true (intercompany treatment approved)."""
    if not settings.allow_consolidated_totals:
        return None
    row = db.execute(filtered(metric_columns(), f)).one()
    return {"code": "ALL", "name": "All companies", "detail_status": "complete", **shape_metrics(row, settings), "expense_lines": 0}


def data_range(db: Session) -> dict[str, str] | None:
    """Return the earliest and latest stored line dates in ISO format, or None if unavailable."""
    lo, hi = db.execute(select(func.min(InvoiceLine.invoice_date), func.max(InvoiceLine.invoice_date))).one()
    return {"min": lo.isoformat(), "max": hi.isoformat()} if lo and hi else None


def last_import(db: Session) -> dict[str, Any] | None:
    """Return metadata for the most recently confirmed batch, or None if none is confirmed."""
    b = db.scalar(select(ImportBatch).where(ImportBatch.status == "confirmed").order_by(ImportBatch.confirmed_at.desc(), ImportBatch.id.desc()))
    if not b:
        return None
    return {"id": b.id, "filename": b.filename, "confirmed_at": b.confirmed_at.isoformat() if b.confirmed_at else None,
            "rows_imported": b.rows_imported, "date_min": b.date_min.isoformat() if b.date_min else None,
            "date_max": b.date_max.isoformat() if b.date_max else None}


def comparison(db: Session, f: LineFilters, current: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Previous-period comparison, only when comparable data really exists."""
    if not (f.date_from and f.date_to) or f.date_to < f.date_from:
        return None
    length = (f.date_to - f.date_from).days + 1
    prev_to = f.date_from - timedelta(days=1)
    prev_from = prev_to - timedelta(days=length - 1)
    lo = db.scalar(select(func.min(InvoiceLine.invoice_date)))
    if lo is None or lo > prev_from:  # stored history does not cover the whole previous period
        return None
    pf = LineFilters(**{**f.__dict__, "date_from": prev_from, "date_to": prev_to})
    prev = {c: Decimal(v) for c, v in db.execute(filtered([Company.code, func.coalesce(func.sum(T), 0)], pf).group_by(Company.code))}
    if not prev:
        return None
    items = []
    for c in current:
        p = prev.get(c["code"], ZERO)
        items.append({"code": c["code"], "net_sales_previous": finance.money(p),
                      "net_sales_change_pct": finance.pct_change(Decimal(str(c["net_sales"])), p)})
    return {"previous_from": prev_from.isoformat(), "previous_to": prev_to.isoformat(), "companies": items}


def trend(db: Session, f: LineFilters, granularity: str) -> dict[str, Any]:
    """Group filtered sales by company and populated day, Monday-based week, or calendar month."""
    rows = db.execute(filtered([InvoiceLine.invoice_date, Company.code, func.coalesce(func.sum(T), 0)], f)
                      .group_by(InvoiceLine.invoice_date, Company.code).order_by(InvoiceLine.invoice_date)).all()
    buckets: dict[date, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    bounds: dict[date, tuple[date, date]] = {}
    codes: list[str] = []
    for d, code, amt in rows:
        if granularity == "week":
            start = d - timedelta(days=d.weekday())
            end = start + timedelta(days=6)
        elif granularity == "month":
            start = d.replace(day=1)
            end = (start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)) - timedelta(days=1)
        else:
            start = end = d
        buckets[start][code] += Decimal(amt)
        bounds[start] = (start, end)
        if code not in codes:
            codes.append(code)
    series = []
    for start in sorted(buckets):
        lo, hi = bounds[start]
        if f.date_from:
            lo = max(lo, f.date_from)
        if f.date_to:
            hi = min(hi, f.date_to)
        label = start.strftime("%b %Y") if granularity == "month" else start.strftime("%d %b")
        series.append({"period": start.isoformat(), "label": label, "date_from": lo.isoformat(), "date_to": hi.isoformat(),
                       "by_company": {c: finance.money(buckets[start].get(c, ZERO)) for c in codes}})
    return {"granularity": granularity, "companies": codes, "series": series}


DIMENSIONS: dict[str, dict[str, Any]] = {
    "salespeople": {"key": Salesperson.normalized_name, "label": Salesperson.display_name, "extra": [Salesperson.is_store], "not_null": None},
    "products": {"key": Product.id, "label": Product.name, "extra": [], "not_null": None},
    "brands": {"key": Brand.name, "label": Brand.name, "extra": [], "not_null": Brand.id},
    "customers": {"key": Customer.id, "label": Customer.name, "extra": [], "not_null": None, "exclude": Customer.name != NO_CUSTOMER},
    "companies": {"key": Company.code, "label": Company.name, "extra": [], "not_null": None},
}


def breakdown(db: Session, f: LineFilters, dim: str, settings: Settings, *, limit: int, offset: int, sort: str, q: str | None) -> dict[str, Any]:
    """Return a ranked page of dimension metrics with per-company sales and the total matching group count."""
    d = DIMENSIONS[dim]
    key, label = d["key"], d["label"]
    metrics = metric_columns()
    group_cols = [key, label, *d["extra"]]
    stmt = filtered([*group_cols, *metrics], f).group_by(*group_cols)
    count_stmt = filtered([func.count(distinct(key))], f)
    if d["not_null"] is not None:
        stmt = stmt.where(d["not_null"].is_not(None))
        count_stmt = count_stmt.where(d["not_null"].is_not(None))
    if d.get("exclude") is not None:
        stmt = stmt.where(d["exclude"])
        count_stmt = count_stmt.where(d["exclude"])
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(label.ilike(like, escape="\\"))
        count_stmt = count_stmt.where(label.ilike(like, escape="\\"))
    order = {"units": "units_sold", "profit": "costed_profit"}.get(sort, "net_sales")
    stmt = stmt.order_by(literal_column_desc(order), label).limit(limit).offset(offset)
    rows = db.execute(stmt).all()
    total = db.scalar(count_stmt) or 0
    keys = [r[0] for r in rows]
    per_company: dict[Any, dict[str, float | None]] = defaultdict(dict)
    if keys:
        cstmt = filtered([key, Company.code, func.coalesce(func.sum(T), 0)], f).where(key.in_(keys)).group_by(key, Company.code)
        for k, code, amt in db.execute(cstmt):
            per_company[k][code] = finance.money(amt)
    items = []
    for r in rows:
        m = shape_metrics(r, settings)
        m.pop("has_data", None)
        item = {"key": str(r[0]), "label": str(r[1]), **m, "is_store": bool(r[2]) if dim == "salespeople" else None,
                "by_company": per_company.get(r[0], {})}
        items.append(item)
    return {"total": int(total), "items": items}


def literal_column_desc(name: str):
    """Order by a trusted SQL metric label descending; the name must not come from user input."""
    from sqlalchemy import desc, literal_column

    return desc(literal_column(name))


def filter_options(db: Session, settings: Settings) -> dict[str, Any]:
    """Return available filter choices alongside the stored date range and latest confirmed import."""
    companies = [{"code": c.code, "name": c.name, "detail_status": c.detail_status} for c in db.scalars(select(Company).order_by(Company.id))]
    sales = [{"key": s.normalized_name, "display": s.display_name, "is_store": s.is_store}
             for s in db.scalars(select(Salesperson).order_by(Salesperson.display_name))]
    brands = list(db.scalars(select(Brand.name).order_by(Brand.name)))
    cats = list(db.scalars(select(InvoiceLine.category).where(InvoiceLine.category.is_not(None)).distinct().order_by(InvoiceLine.category)))
    dr = data_range(db)
    return {"companies": companies, "salespeople": sales, "brands": brands, "categories": cats,
            "date_min": dr["min"] if dr else None, "date_max": dr["max"] if dr else None, "last_import": last_import(db)}


def build_warnings(db: Session, companies: list[dict[str, Any]], settings: Settings, last: dict | None) -> list[dict[str, str]]:
    """Build dashboard notices for missing imports, unreliable costs, intercompany sales and incomplete companies."""
    w: list[dict[str, str]] = []
    if last is None:
        w.append({"code": "NO_DATA", "severity": "info", "message": "No data has been imported yet. Go to Upload Reports to import a workbook."})
        return w
    for c in companies:
        if c["has_data"] and c["cost_data_status"] == "incomplete":
            cov = c["cost_coverage_pct"]
            suffix = "" if cov is None else f" (cost recorded for {cov:.0f}% of net sales)"
            w.append({"code": "COST_INCOMPLETE", "severity": "warning", "message": f"{c['name']}: Cost data incomplete{suffix}; profit and margin are withheld."})
        if c["has_data"] and c.get("customer_data") == "missing":
            w.append({"code": "CUSTOMER_MISSING", "severity": "warning", "message": f"{c['name']}: customer names are not in the imported data, so customer analysis and intercompany checks are not available for it."})
        if c["has_data"] and c["intercompany_sales"]:
            w.append({"code": "INTERCOMPANY", "severity": "warning", "message": f"{c['name']}: AED {c['intercompany_sales']:,.2f} of sales are to possible intercompany customers and are not eliminated."})
    incomplete = list(db.scalars(select(Company.name).where(Company.detail_status == "incomplete")))
    for name in incomplete:
        w.append({"code": "COMPANY_INCOMPLETE", "severity": "warning", "message": f"{name} has no confirmed transaction-level source and is shown as incomplete."})
    return w
