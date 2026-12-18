"""Shared filter model + base query used by dashboard, analytics, transactions and exports."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Annotated

from fastapi import Query
from sqlalchemy import Select, and_, or_, select

from app.models import Brand, Company, InvoiceLine, Product, Salesperson


@dataclass
class LineFilters:
    date_from: date | None = None
    date_to: date | None = None
    companies: list[str] = field(default_factory=list)
    salesperson: str | None = None
    product_id: int | None = None
    product: str | None = None
    brand: str | None = None
    category: str | None = None
    line_type: str | None = None
    cost_status: str | None = None
    q: str | None = None

    def as_dict(self) -> dict:
        """Return active filter values, omitting empty values and the 'all' sentinel."""
        return {k: v for k, v in self.__dict__.items() if v not in (None, "", [], "all")}


def filters_dep(
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    company: Annotated[str | None, Query(max_length=100)] = None,
    salesperson: Annotated[str | None, Query(max_length=100)] = None,
    product_id: Annotated[int | None, Query()] = None,
    product: Annotated[str | None, Query(max_length=200)] = None,
    brand: Annotated[str | None, Query(max_length=100)] = None,
    category: Annotated[str | None, Query(max_length=200)] = None,
    line_type: Annotated[str | None, Query(pattern="^(sale|return|expense)$")] = None,
    cost_status: Annotated[str | None, Query(pattern="^(present|missing)$")] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> LineFilters:
    """Build line filters from query parameters, normalizing company codes and salesperson keys."""
    return LineFilters(
        date_from=date_from, date_to=date_to,
        companies=[c.strip().upper() for c in company.split(",") if c.strip()] if company else [],
        salesperson=salesperson.strip().upper() if salesperson else None,
        product_id=product_id, product=product, brand=brand, category=category, line_type=line_type,
        cost_status=cost_status, q=q,
    )


def _like(text: str) -> str:
    """Wrap literal search text in SQL substring wildcards, escaping LIKE metacharacters."""
    esc = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{esc}%"


def base_from(stmt: Select) -> Select:
    """Join every dimension used by filters (all small tables)."""
    return (
        stmt.select_from(InvoiceLine)
        .join(Company, Company.id == InvoiceLine.company_id)
        .join(Product, Product.id == InvoiceLine.product_id)
        .join(Salesperson, Salesperson.id == InvoiceLine.salesperson_id)
        .outerjoin(Brand, Brand.id == InvoiceLine.brand_id)
    )


def apply_filters(stmt: Select, f: LineFilters, *, ignore_dates: bool = False, default_exclude_expense: bool = True) -> Select:
    """Restrict a joined line query; dates are inclusive and expenses are excluded by default."""
    conds = []
    if not ignore_dates:
        if f.date_from:
            conds.append(InvoiceLine.invoice_date >= f.date_from)
        if f.date_to:
            conds.append(InvoiceLine.invoice_date <= f.date_to)
    if f.companies:
        conds.append(Company.code.in_(f.companies))
    if f.salesperson:
        conds.append(Salesperson.normalized_name == f.salesperson)
    if f.product_id is not None:
        conds.append(InvoiceLine.product_id == f.product_id)
    if f.product:
        conds.append(Product.name.ilike(_like(f.product), escape="\\"))
    if f.brand:
        conds.append(Brand.name == f.brand)
    if f.category:
        conds.append(InvoiceLine.category == f.category)
    if f.line_type:
        conds.append(InvoiceLine.line_type == f.line_type)
    elif default_exclude_expense:
        conds.append(InvoiceLine.line_type != "expense")
    if f.cost_status:
        conds.append(InvoiceLine.cost_status == f.cost_status)
    if f.q:
        t = _like(f.q)
        conds.append(or_(
            InvoiceLine.move.ilike(t, escape="\\"), Product.name.ilike(t, escape="\\"),
            Salesperson.normalized_name.ilike(t, escape="\\"), Salesperson.display_name.ilike(t, escape="\\"),
            InvoiceLine.so_reference.ilike(t, escape="\\"),
        ))
    return stmt.where(and_(*conds)) if conds else stmt


def filtered(columns: list, f: LineFilters, **kw) -> Select:
    """Select the requested columns from dimension-joined lines using the supplied filter options."""
    return apply_filters(base_from(select(*columns)), f, **kw)
