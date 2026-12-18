"""Report definitions + CSV/XLSX writers. Every export honours the active filters and neutralises spreadsheet formulas."""
from __future__ import annotations

import csv
import io
from decimal import Decimal
from itertools import chain, islice
from typing import Any, Iterable

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Brand, Company, Customer, ImportBatch, ImportValidationIssue, InvoiceLine, Product, Salesperson
from app.repositories import analytics
from app.repositories.filters import LineFilters, filtered

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

CATALOG = [
    {"kind": "transactions", "title": "Transaction details", "description": "Every invoice line matching the active filters."},
    {"kind": "sales", "title": "Sales summary", "description": "Net sales per day, SPT Main and SPT NT kept separate."},
    {"kind": "salesperson", "title": "Sales by salesperson", "description": "Net sales, units, returns and (where costs exist) profit per salesperson."},
    {"kind": "product", "title": "Sales by product", "description": "Net sales and units per product."},
    {"kind": "customer", "title": "Sales by customer", "description": "Net sales per customer, with possible intercompany customers marked."},
    {"kind": "company", "title": "Company comparison", "description": "SPT Main and SPT NT side by side (not consolidated)."},
    {"kind": "returns", "title": "Returns", "description": "Return/credit-note lines matching the active filters."},
    {"kind": "data_quality", "title": "Data-quality report", "description": "Validation issues from the most recent confirmed import."},
]


def safe_cell(value: Any) -> Any:
    """Text that could be executed as a formula by Excel/Sheets is prefixed with an apostrophe. Numbers are untouched."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def _num(v: Any) -> Any:
    """Convert decimal amounts to spreadsheet numbers without changing other column types."""
    if isinstance(v, Decimal):
        return float(v)
    return v


def _txn_rows(db: Session, f: LineFilters, only_returns: bool = False) -> tuple[list[str], Iterable[list[Any]]]:
    """Yield invoice lines with source references, optionally restricting the report to returns."""
    if only_returns:
        f = LineFilters(**{**f.__dict__, "line_type": "return"})
    cols = [InvoiceLine.invoice_date, Company.name, InvoiceLine.move, Customer.name, Customer.is_intercompany, Salesperson.display_name,
            Product.name, Brand.name, InvoiceLine.category, InvoiceLine.department, InvoiceLine.qty, InvoiceLine.taxable_amount,
            InvoiceLine.cost, InvoiceLine.cost_status, InvoiceLine.line_type, InvoiceLine.company_profit_source,
            InvoiceLine.company_profit_pct_source, InvoiceLine.so_reference, InvoiceLine.source_sheet, InvoiceLine.source_row]
    header = ["Date", "Company", "Invoice (Move)", "Customer", "Possible intercompany", "Salesperson", "Product", "Brand", "Category", "Department",
              "Qty", "Taxable amount", "Cost", "Cost status", "Line type", "Company profit (source)", "Company profit % (source)",
              "SO reference", "Source sheet", "Source row"]
    stmt = filtered(cols, f, default_exclude_expense=f.line_type is None).order_by(InvoiceLine.invoice_date, InvoiceLine.id)
    rows = ([r[0].isoformat(), *[_num(x) for x in r[1:4]], "Yes" if r[4] else "No", *[_num(x) for x in r[5:]]] for r in db.execute(stmt))
    return header, rows


def _breakdown_rows(db: Session, f: LineFilters, settings: Settings, dim: str, label: str) -> tuple[list[str], list[list[Any]]]:
    """Map ranked analytics to export rows, labeling missing profit rather than treating it as zero."""
    data = analytics.breakdown(db, f, dim, settings, limit=200, offset=0, sort="net_sales", q=None)
    header = [label, "Net sales", "Units sold", "Invoices", "Return value", "Gross profit", "Gross margin %", "Cost data status", "Cost coverage %", "Intercompany sales"]
    rows = [[i["label"] + (" (Store - not an individual)" if i.get("is_store") else ""), i["net_sales"], i["units_sold"], i["invoice_count"], i["return_value"],
             i["gross_profit"] if i["gross_profit"] is not None else "Cost data incomplete",
             i["gross_margin_pct"] if i["gross_margin_pct"] is not None else "Cost data incomplete",
             i["cost_data_status"], i["cost_coverage_pct"], i["intercompany_sales"]] for i in data["items"]]
    return header, rows


def build_report(db: Session, settings: Settings, kind: str, f: LineFilters) -> tuple[str, list[str], Iterable[list[Any]]]:
    """Select the data and columns shared by every download format for a report."""
    if kind == "transactions":
        h, r = _txn_rows(db, f)
        return "transactions", h, r
    if kind == "returns":
        h, r = _txn_rows(db, f, only_returns=True)
        return "returns", h, r
    if kind == "sales":
        t = analytics.trend(db, f, "day")
        codes = t["companies"]
        return "sales_by_day", ["Date", *[f"{c} net sales" for c in codes]], [[s["period"], *[s["by_company"].get(c) for c in codes]] for s in t["series"]]
    if kind in {"salesperson", "product", "customer", "company"}:
        dim = {"salesperson": "salespeople", "product": "products", "customer": "customers", "company": "companies"}[kind]
        h, r = _breakdown_rows(db, f, settings, dim, kind.capitalize())
        return f"{kind}_report", h, r
    if kind == "data_quality":
        batch = db.scalar(select(ImportBatch).where(ImportBatch.status == "confirmed").order_by(ImportBatch.confirmed_at.desc(), ImportBatch.id.desc()))
        header = ["Batch", "File", "Severity", "Code", "Message", "Sheet", "Source row", "Field", "Value"]
        if not batch:
            return "data_quality", header, []
        issues = db.scalars(select(ImportValidationIssue).where(ImportValidationIssue.batch_id == batch.id).order_by(ImportValidationIssue.id))
        return "data_quality", header, ([batch.id, batch.filename, i.severity, i.code, i.message, i.sheet, i.source_row, i.field, i.value] for i in issues)
    raise KeyError(kind)


def to_csv(header: list[str], rows: Iterable[list[Any]]) -> Iterable[bytes]:
    """Stream UTF-8 CSV with a BOM for Excel and formula-safe text cells."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    yield b"\xef\xbb\xbf"  # UTF-8 BOM so Excel opens non-ASCII text correctly
    w.writerow([safe_cell(h) for h in header])
    for row in rows:
        w.writerow([safe_cell(c) for c in row])
        if buf.tell() > 64_000:
            yield buf.getvalue().encode()
            buf.seek(0)
            buf.truncate()
    yield buf.getvalue().encode()


def _append_sheet(wb: Workbook, name: str, header: list[str], rows: Iterable[list[Any]]) -> None:
    """Write one worksheet without retaining the report's rows in the workbook object."""
    ws = wb.create_sheet(title=name[:31])
    rows = iter(rows)
    sample = list(islice(rows, 200))  # widths come from the first rows, so large reports still stream
    for i, width in enumerate(_column_widths(header, sample), start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "A2"
    ws.append([_text_cell(ws, h) for h in header])
    for row in chain(sample, rows):
        ws.append([_text_cell(ws, c) for c in row])


def _column_widths(header: list[str], sample: list[list[Any]]) -> list[float]:
    """Width in characters that fits the header and typical values, kept between 10 and 60."""
    widths = []
    for i, h in enumerate(header):
        longest = len(str(h))
        for row in sample:
            if i < len(row) and row[i] is not None:
                v = row[i]
                longest = max(longest, len(f"{v:,.2f}") if isinstance(v, float) else len(str(v)))
        widths.append(float(min(max(longest + 2, 10), 60)))
    return widths


def _workbook_bytes(wb: Workbook) -> bytes:
    """Finalize the write-only workbook for use as a download or ZIP member."""
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def to_xlsx(name: str, header: list[str], rows: Iterable[list[Any]]) -> bytes:
    """Build the single-sheet workbook used by individual and bundled exports."""
    wb = Workbook(write_only=True)
    _append_sheet(wb, name, header, rows)
    return _workbook_bytes(wb)


def consolidated_xlsx(db: Session, settings: Settings, f: LineFilters) -> bytes:
    """Include every catalog report as a named worksheet, even when its selection is empty."""
    wb = Workbook(write_only=True)
    for report in CATALOG:
        _, header, rows = build_report(db, settings, report["kind"], f)
        _append_sheet(wb, report["title"], header, rows)
    return _workbook_bytes(wb)


def _text_cell(ws, value: Any):
    """Force strings to Excel text while preserving native numeric and empty cells."""
    value = safe_cell(value)
    if isinstance(value, str):
        c = WriteOnlyCell(ws, value=value)
        c.data_type = "s"  # force text: never parsed as a formula
        return c
    return value
