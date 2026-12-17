"""Transaction explorer + invoice drill-down."""
from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.domain import finance
from app.domain.normalize import split_move
from app.models import Brand, Company, Customer, ImportValidationIssue, Invoice, InvoiceLine, Product, Salesperson
from app.repositories.filters import LineFilters, base_from, filters_dep, filtered
from app.security import PROTECTED

router = APIRouter(prefix="/api/transactions", tags=["transactions"], dependencies=PROTECTED)

SORTS = {
    "date": InvoiceLine.invoice_date, "company": Company.name, "invoice": InvoiceLine.move, "customer": Customer.name,
    "salesperson": Salesperson.display_name, "product": Product.name, "brand": Brand.name, "qty": InvoiceLine.qty,
    "taxable": InvoiceLine.taxable_amount,
}


def issue_counts(db: Session, rows: list) -> dict[tuple[int, str, int], list[ImportValidationIssue]]:
    """Validation issues attached to specific source rows (batch, sheet, row)."""
    if not rows:
        return {}
    batches = {r.import_batch_id for r in rows}
    wanted = {(r.import_batch_id, r.source_sheet, r.source_row) for r in rows}
    out: dict[tuple[int, str, int], list[ImportValidationIssue]] = {}
    q = select(ImportValidationIssue).where(ImportValidationIssue.batch_id.in_(batches), ImportValidationIssue.source_row.is_not(None))
    for i in db.scalars(q):
        k = (i.batch_id, i.sheet or "", i.source_row)
        if k in wanted:
            out.setdefault(k, []).append(i)
    return out


@router.get("")
def list_transactions(
    f: LineFilters = Depends(filters_dep),
    sort: Annotated[Literal["date", "company", "invoice", "customer", "salesperson", "product", "brand", "qty", "taxable"], Query()] = "date",
    dir: Annotated[Literal["asc", "desc"], Query()] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
    db: Session = Depends(get_db),
):
    """Page matching lines while computing company totals over the entire filtered selection."""
    cols = [
        InvoiceLine.id, InvoiceLine.invoice_date, Company.code.label("company_code"), Company.name.label("company_name"),
        InvoiceLine.move, Customer.name.label("customer"), InvoiceLine.customer_id, Customer.is_intercompany,
        Salesperson.display_name.label("salesperson"), Salesperson.normalized_name.label("salesperson_key"),
        Product.name.label("product"), InvoiceLine.product_id, Brand.name.label("brand"), InvoiceLine.category,
        InvoiceLine.department, InvoiceLine.qty, InvoiceLine.taxable_amount, InvoiceLine.cost, InvoiceLine.cost_status,
        InvoiceLine.line_type, InvoiceLine.source_sheet, InvoiceLine.source_row, InvoiceLine.import_batch_id,
    ]
    order = (asc if dir == "asc" else desc)(SORTS[sort])
    stmt = filtered(cols, f).order_by(order, InvoiceLine.id.desc()).limit(page_size).offset((page - 1) * page_size)
    rows = db.execute(stmt).all()
    total = db.scalar(filtered([func.count(InvoiceLine.id)], f)) or 0
    totals = db.execute(filtered([Company.code, func.coalesce(func.sum(InvoiceLine.taxable_amount), 0), func.count(InvoiceLine.id)], f).group_by(Company.code)).all()
    flags = issue_counts(db, rows)
    items = []
    for r in rows:
        number, _ = split_move(r.move)
        items.append({
            "id": r.id, "date": r.invoice_date.isoformat(), "company_code": r.company_code, "company_name": r.company_name,
            "invoice_number": number, "customer": r.customer, "customer_id": r.customer_id, "salesperson": r.salesperson,
            "salesperson_key": r.salesperson_key, "product": r.product, "product_id": r.product_id, "brand": r.brand,
            "category": r.category, "department": r.department, "qty": float(r.qty), "taxable_amount": finance.money(r.taxable_amount),
            "cost": finance.money(r.cost), "cost_status": r.cost_status, "line_type": r.line_type, "is_return": r.line_type == "return",
            "intercompany": bool(r.is_intercompany), "source_sheet": r.source_sheet, "source_row": r.source_row,
            "flag_count": len(flags.get((r.import_batch_id, r.source_sheet, r.source_row), [])),
        })
    return {"total": int(total), "page": page, "page_size": page_size,
            "totals_by_company": [{"code": c, "net_sales": finance.money(s), "lines": int(n)} for c, s, n in totals], "items": items}


@router.get("/invoice")
def invoice_detail(company: str, number: Annotated[str, Query(min_length=1, max_length=120)], db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    """Look up a company-scoped invoice with its source rows, validation flags and cost coverage."""
    inv = db.execute(
        select(Invoice, Company, Customer).join(Company, Company.id == Invoice.company_id).join(Customer, Customer.id == Invoice.customer_id)
        .where(Company.code == company.upper(), Invoice.number == number.upper())
    ).first()
    if not inv:
        raise HTTPException(404, "Invoice not found")
    invoice, comp, cust = inv
    cols = [InvoiceLine, Product.name.label("product"), Brand.name.label("brand")]
    rows = db.execute(base_from(select(*cols)).where(InvoiceLine.invoice_id == invoice.id).order_by(InvoiceLine.source_row)).all()
    flags = issue_counts(db, [r.InvoiceLine for r in rows])
    lines = []
    total = cost = qty = costed = Decimal(0)
    for r in rows:
        ln = r.InvoiceLine
        total += ln.taxable_amount
        qty += ln.qty
        cost += ln.cost
        if ln.cost_status == "present":
            costed += ln.taxable_amount
        lines.append({
            "id": ln.id, "product": r.product, "brand": r.brand, "category": ln.category, "department": ln.department,
            "qty": float(ln.qty), "taxable_amount": finance.money(ln.taxable_amount), "cost": finance.money(ln.cost),
            "cost_status": ln.cost_status, "line_type": ln.line_type, "so_reference": ln.so_reference, "move": ln.move,
            "company_profit_source": finance.money(ln.company_profit_source),
            "company_profit_pct_source": None if ln.company_profit_pct_source is None else float(ln.company_profit_pct_source),
            "source_sheet": ln.source_sheet, "source_row": ln.source_row, "import_batch_id": ln.import_batch_id,
            "flags": [{"severity": i.severity, "code": i.code, "message": i.message} for i in flags.get((ln.import_batch_id, ln.source_sheet, ln.source_row), [])],
        })
    return {
        "company_code": comp.code, "company_name": comp.name, "number": invoice.number, "note": invoice.note,
        "date": invoice.invoice_date.isoformat(), "customer": cust.name, "intercompany": cust.is_intercompany, "is_return": invoice.is_return,
        "totals": {"net_sales": finance.money(total), "qty": float(qty), "cost": finance.money(cost),
                   "cost_data_status": finance.cost_data_status(costed, total, settings.cost_coverage_min)},
        "lines": lines,
    }
