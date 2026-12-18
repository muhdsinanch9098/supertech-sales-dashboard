"""Import orchestration: upload -> analyse -> store preview -> confirm (transactional, idempotent)."""
from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.normalize import display_salesperson, is_intercompany, is_store, norm_customer, split_move
from app.importing.parser import Analysis, Issue, ParsedRow, sha256_file
from app.importing.sources import ExcelSource
from app.models import (
    Brand,
    Company,
    Customer,
    ImportBatch,
    ImportValidationIssue,
    Invoice,
    InvoiceLine,
    Product,
    Salesperson,
    utcnow,
)
from app.security import audit

log = logging.getLogger("supertech.import")
COMPANY_DEFS = [
    ("SPT_MAIN", "SPT Main", "complete", None),
    ("SPT_NT", "SPT NT", "complete", None),
    ("SPT_GLOBAL", "SPT Global", "incomplete", "No confirmed transaction-level source yet."),
]
XLSX_MAGIC = b"PK\x03\x04"


def ensure_companies(db: Session) -> dict[str, Company]:
    """Flush missing predefined companies and return all companies keyed by code, without committing."""
    existing = {c.code: c for c in db.scalars(select(Company))}
    for code, name, status, notes in COMPANY_DEFS:
        if code not in existing:
            c = Company(code=code, name=name, detail_status=status, notes=notes)
            db.add(c)
            existing[code] = c
    db.flush()
    return existing


# ---------------------------------------------------------------- upload / preview
def save_upload(content: bytes, filename: str, settings: Settings) -> Path:
    """Check extension, size and ZIP signature before writing the bytes to a generated upload path."""
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(415, "Only .xlsx workbooks are supported. Please save the file as .xlsx and upload again.")
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB.")
    if not content.startswith(XLSX_MAGIC):
        raise HTTPException(415, "The file is not a valid .xlsx workbook.")
    folder = Path(settings.upload_dir)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}.xlsx"  # server-generated name: never trust the client's file name
    path.write_bytes(content)
    return path


def _rows_by_company(analysis: Analysis) -> dict[str, list[ParsedRow]]:
    """Group accepted rows by company, preserving their source order within each group."""
    by_company: dict[str, list[ParsedRow]] = defaultdict(list)
    for r in analysis.all_rows:
        by_company[r.company_code].append(r)
    return by_company


def _overlap(db: Session, analysis: Analysis, companies: dict[str, Company]) -> dict[str, Any] | None:
    """Compare the file with data already stored. Never modifies anything."""
    out = []
    for code, rows in _rows_by_company(analysis).items():
        comp = companies.get(code)
        if comp is None or comp.id is None:
            continue
        keys = [r.line_key for r in rows]
        matching = 0
        for i in range(0, len(keys), 500):
            matching += db.scalar(select(func.count()).select_from(InvoiceLine).where(InvoiceLine.company_id == comp.id, InvoiceLine.line_key.in_(keys[i:i + 500]))) or 0
        dmin, dmax = min(r.invoice_date for r in rows), max(r.invoice_date for r in rows)
        in_range = db.scalar(select(func.count()).select_from(InvoiceLine).where(InvoiceLine.company_id == comp.id, InvoiceLine.invoice_date >= dmin, InvoiceLine.invoice_date <= dmax)) or 0
        if matching or in_range:
            out.append({"code": code, "name": comp.name, "matching_existing_lines": matching, "existing_lines_in_range": in_range})
    return {"companies": out} if out else None


def create_preview(db: Session, settings: Settings, content: bytes, filename: str, actor: str) -> ImportBatch:
    """Save and analyze the upload, then commit a preview and its findings without importing invoice lines."""
    path = save_upload(content, filename, settings)
    analysis = ExcelSource(path, settings).analyze()
    companies = ensure_companies(db)
    sha = sha256_file(path)
    issues = list(analysis.issues)

    prior = db.scalar(select(ImportBatch).where(ImportBatch.sha256 == sha, ImportBatch.status == "confirmed").order_by(ImportBatch.id.desc()))
    if prior:
        issues.append(Issue("warning", "FILE_ALREADY_IMPORTED", f"This exact file was already imported in batch #{prior.id} on {prior.confirmed_at:%d %b %Y}. Importing again will skip every existing line."))
    overlap = _overlap(db, analysis, companies)
    if overlap:
        for c in overlap["companies"]:
            issues.append(Issue("warning", "OVERLAP", f"{c['name']}: {c['matching_existing_lines']} line(s) in this file already exist and {c['existing_lines_in_range']} stored line(s) fall in the same date range. You must choose how to handle this before importing."))
    batch = ImportBatch(
        filename=Path(filename).name[:300], sha256=sha, size_bytes=len(content), stored_path=str(path), uploaded_by=actor,
        status="previewed", date_min=analysis.date_min, date_max=analysis.date_max,
        rows_total=sum(s.raw_rows for s in analysis.sheets if s.role == "transactions"),
        rows_rejected=sum(s.rejected for s in analysis.sheets),
        summary={
            "blocking_errors": analysis.blocking_errors,
            "overlap": overlap,
            "sheets": [
                {
                    "name": s.name, "role": s.role, "company_code": s.company_code,
                    "company_status": next((c.detail_status for c in companies.values() if c.code == s.company_code), None),
                    "columns": [c for c in s.columns if c != "Customer"],
                    "missing_columns": [c for c in s.missing_columns if c != "Customer"], "rows": s.raw_rows,
                    "date_min": s.date_min.isoformat() if s.date_min else None,
                    "date_max": s.date_max.isoformat() if s.date_max else None,
                    "taxable_total": float(s.taxable_total) if s.taxable_total is not None else None,
                    "sample_rows": [
                        {"row": sample["row"], "values": {k: v for k, v in sample["values"].items() if k != "Customer"}}
                        for sample in s.samples
                    ],
                }
                for s in analysis.sheets
            ],
        },
    )
    db.add(batch)
    db.flush()
    db.add_all(
        ImportValidationIssue(batch_id=batch.id, severity=i.severity, code=i.code, message=i.message, sheet=i.sheet,
                              source_row=i.row, field=i.field, value=(i.value[:500] if i.value else None))
        for i in issues
    )
    db.commit()
    audit(db, actor, "import_upload", "import_batch", batch.id, filename=batch.filename, sha256=sha)
    return batch


# ---------------------------------------------------------------- confirm
@dataclass
class ConfirmResult:
    imported: int
    skipped_existing: int
    rejected: int


def _dimension_maps(db: Session) -> dict[str, dict[str, Any]]:
    """Load existing customers, products, brands and salespeople into keyed lookup caches."""
    return {
        "customers": {c.normalized_name: c for c in db.scalars(select(Customer))},
        "products": {p.name: p for p in db.scalars(select(Product))},
        "brands": {b.name: b for b in db.scalars(select(Brand))},
        "sales": {s.normalized_name: s for s in db.scalars(select(Salesperson))},
    }


def confirm_batch(db: Session, settings: Settings, batch: ImportBatch, overlap_mode: str | None, acknowledge: bool, actor: str) -> ConfirmResult:
    """Validate confirmation requirements and commit new lines atomically; repeat confirmations return stored counts."""
    if batch.status == "confirmed":  # idempotent: confirming twice returns the stored result
        return ConfirmResult(batch.rows_imported, batch.rows_skipped_existing, batch.rows_rejected)
    if batch.status != "previewed":
        raise HTTPException(409, {"code": "batch_not_confirmable", "status": batch.status})
    blocking = (batch.summary or {}).get("blocking_errors") or []
    if blocking:
        raise HTTPException(422, {"code": "blocking_errors", "errors": blocking})

    path = Path(batch.stored_path)
    if not path.exists() or sha256_file(path) != batch.sha256:
        raise HTTPException(422, {"code": "blocking_errors", "errors": ["The uploaded file is no longer available or was modified. Please upload it again."]})
    analysis = ExcelSource(path, settings).analyze()  # re-read the stored file; never trust cached rows
    companies = ensure_companies(db)

    overlap = _overlap(db, analysis, companies)
    if overlap and overlap_mode not in {"skip_existing"}:
        raise HTTPException(409, {"code": "overlap_confirmation_required", "overlap": overlap})
    has_findings = db.scalar(select(func.count()).select_from(ImportValidationIssue).where(ImportValidationIssue.batch_id == batch.id, ImportValidationIssue.severity.in_(["error", "warning"]))) or 0
    if has_findings and not acknowledge:
        raise HTTPException(409, {"code": "warnings_not_acknowledged"})

    dims = _dimension_maps(db)
    imported = skipped = 0
    try:
        invoice_cache: dict[tuple[int, str], Invoice] = {}
        for code, rows in _rows_by_company(analysis).items():
            comp = companies[code]
            existing = set()
            keys = [r.line_key for r in rows]
            for i in range(0, len(keys), 500):
                existing.update(db.scalars(select(InvoiceLine.line_key).where(InvoiceLine.company_id == comp.id, InvoiceLine.line_key.in_(keys[i:i + 500]))))
            for r in rows:
                if r.line_key in existing:
                    skipped += 1
                    continue
                cust = _get_customer(db, dims, r.customer, settings)
                prod = _get_product(db, dims, r)
                sp = _get_salesperson(db, dims, r.salesperson, settings)
                invoice_id = None
                number, note = split_move(r.move)
                if number and r.line_type != "expense":
                    inv = invoice_cache.get((comp.id, number)) or db.scalar(select(Invoice).where(Invoice.company_id == comp.id, Invoice.number == number))
                    if inv is None:
                        inv = Invoice(company_id=comp.id, number=number, note=note, invoice_date=r.invoice_date, customer_id=cust.id,
                                      is_return=r.line_type == "return", import_batch_id=batch.id)
                        db.add(inv)
                        db.flush()
                    invoice_cache[(comp.id, number)] = inv
                    invoice_id = inv.id
                db.add(InvoiceLine(
                    company_id=comp.id, invoice_id=invoice_id, import_batch_id=batch.id, line_key=r.line_key,
                    source_sheet=r.sheet, source_row=r.row, line_type=r.line_type, invoice_date=r.invoice_date,
                    customer_id=cust.id, product_id=prod.id, brand_id=_get_brand_id(db, dims, r.brand), salesperson_id=sp.id,
                    category=r.category, department=r.department, move=r.move, so_reference=r.so_reference,
                    qty=r.qty, product_cost=r.product_cost, sold_cost=r.sold_cost, total_sold_cost=r.total_sold_cost,
                    taxable_amount=r.taxable, cost=r.cost, company_profit_source=r.profit_source,
                    company_profit_pct_source=r.pct_source, cost_status=r.cost_status,
                ))
                imported += 1
        batch.status = "confirmed"
        batch.overlap_mode = overlap_mode if overlap else None
        batch.rows_imported = imported
        batch.rows_skipped_existing = skipped
        batch.rows_rejected = sum(s.rejected for s in analysis.sheets)
        batch.confirmed_at = utcnow()
        batch.confirmed_by = actor
        db.commit()  # single transaction: either every line is stored or none
    except Exception:
        db.rollback()
        log.exception("Import of batch %s failed; transaction rolled back", batch.id)
        failed = db.get(ImportBatch, batch.id)
        if failed:
            failed.status = "failed"
            db.commit()
        raise HTTPException(500, "The import failed and nothing was saved. Please try again or contact support.")
    audit(db, actor, "import_confirm", "import_batch", batch.id, imported=imported, skipped_existing=skipped, overlap_mode=overlap_mode)
    return ConfirmResult(imported, skipped, batch.rows_rejected)


def _get_customer(db: Session, dims: dict, name: str, settings: Settings) -> Customer:
    """Reuse a normalized customer or create, classify and cache one from its source name."""
    key = norm_customer(name)
    obj = dims["customers"].get(key)
    if obj is None:
        obj = Customer(name=name, normalized_name=key, is_intercompany=is_intercompany(name, settings.intercompany_patterns))
        db.add(obj)
        db.flush()
        dims["customers"][key] = obj
    return obj


def _get_brand_id(db: Session, dims: dict, brand: str | None) -> int | None:
    """Return None for a blank brand; otherwise reuse or create its database ID by exact name."""
    if not brand:
        return None
    b = dims["brands"].get(brand)
    if b is None:
        b = Brand(name=brand)
        db.add(b)
        db.flush()
        dims["brands"][brand] = b
    return b.id


def _get_product(db: Session, dims: dict, r: ParsedRow) -> Product:
    """Reuse or create the named product, filling its brand only when no brand is recorded."""
    brand_id = _get_brand_id(db, dims, r.brand)
    p = dims["products"].get(r.product)
    if p is None:
        p = Product(name=r.product, brand_id=brand_id)
        db.add(p)
        db.flush()
        dims["products"][r.product] = p
    elif p.brand_id is None and brand_id is not None:
        p.brand_id = brand_id
    return p


def _get_salesperson(db: Session, dims: dict, normalized: str, settings: Settings) -> Salesperson:
    """Reuse a salesperson by normalized key or create one with the configured display alias and store flag."""
    s = dims["sales"].get(normalized)
    if s is None:
        s = Salesperson(normalized_name=normalized, display_name=display_salesperson(normalized, settings.salesperson_aliases), is_store=is_store(normalized))
        db.add(s)
        db.flush()
        dims["sales"][normalized] = s
    return s
