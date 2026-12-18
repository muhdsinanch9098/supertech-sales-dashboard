"""Import endpoints: upload, preview, validation, confirm, cancel, history."""
from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.importing import service
from app.models import AppSession, ImportBatch, ImportValidationIssue
from app.privacy import public_sheets, visible_issue_clause
from app.security import PROTECTED, audit, current_session

router = APIRouter(prefix="/api/imports", tags=["imports"], dependencies=PROTECTED)
SEVERITY_RANK = {"error": 0, "warning": 1, "info": 2}


class ConfirmBody(BaseModel):
    overlap_mode: Literal["skip_existing"] | None = None
    acknowledge_warnings: bool = False


def _severity_counts(db: Session, batch_id: int) -> dict[str, int]:
    """Include zero counts so the preview and validation views show the same categories."""
    counts = dict(db.execute(
        select(ImportValidationIssue.severity, func.count())
        .where(ImportValidationIssue.batch_id == batch_id, *visible_issue_clause())
        .group_by(ImportValidationIssue.severity)
    ).all())
    return {severity: counts.get(severity, 0) for severity in SEVERITY_RANK}


def batch_out(db: Session, b: ImportBatch) -> dict[str, Any]:
    """Project stored batch state into the public summary, including confirmation blockers."""
    summary = b.summary or {}
    blocking = summary.get("blocking_errors") or []
    return {
        "id": b.id, "filename": b.filename, "sha256": b.sha256, "size_bytes": b.size_bytes, "status": b.status,
        "uploaded_by": b.uploaded_by, "created_at": b.created_at.isoformat(),
        "confirmed_at": b.confirmed_at.isoformat() if b.confirmed_at else None, "confirmed_by": b.confirmed_by,
        "date_min": b.date_min.isoformat() if b.date_min else None, "date_max": b.date_max.isoformat() if b.date_max else None,
        "rows_total": b.rows_total, "rows_imported": b.rows_imported, "rows_skipped_existing": b.rows_skipped_existing,
        "rows_rejected": b.rows_rejected, "overlap_mode": b.overlap_mode,
        "issue_counts": _severity_counts(db, b.id),
        "can_confirm": b.status == "previewed" and not blocking, "blocking_errors": blocking,
        "overlap": summary.get("overlap") if b.status == "previewed" else None,
    }


def get_batch(db: Session, batch_id: int) -> ImportBatch:
    """Resolve the batch or return the same not-found error across import endpoints."""
    b = db.get(ImportBatch, batch_id)
    if not b:
        raise HTTPException(404, "Import not found")
    return b


@router.post("/upload", status_code=201)
async def upload(file: Annotated[UploadFile, File()], db: Session = Depends(get_db), settings: Settings = Depends(get_settings), sess: AppSession = Depends(current_session)):
    """Stage a workbook for review without writing its invoice lines."""
    content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    batch = service.create_preview(db, settings, content, file.filename or "upload.xlsx", sess.email)
    return batch_out(db, batch)


# NOTE: declared before "/{batch_id}" so "history" is not parsed as an id.
@router.get("/history")
def history(page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 25, db: Session = Depends(get_db)):
    """List batches newest first, including unconfirmed and cancelled uploads."""
    total = db.scalar(select(func.count()).select_from(ImportBatch)) or 0
    rows = db.scalars(select(ImportBatch).order_by(ImportBatch.id.desc()).limit(page_size).offset((page - 1) * page_size)).all()
    return {"total": total, "items": [batch_out(db, b) for b in rows]}


@router.get("/{batch_id}")
def get_import(batch_id: int, db: Session = Depends(get_db)):
    """Return the batch's current state and eligibility for confirmation."""
    return batch_out(db, get_batch(db, batch_id))


@router.get("/{batch_id}/preview")
def preview(batch_id: int, db: Session = Depends(get_db)):
    """Return the stored sheet summaries without reparsing the uploaded workbook."""
    b = get_batch(db, batch_id)
    return {"batch": batch_out(db, b), "sheets": public_sheets((b.summary or {}).get("sheets", []))}


@router.get("/{batch_id}/validation")
def validation(
    batch_id: int,
    severity: Annotated[str | None, Query(pattern="^(error|warning|info)$")] = None,
    code: Annotated[str | None, Query(max_length=40)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
    db: Session = Depends(get_db),
):
    """Page matching issues, but keep severity and code counts scoped to the entire batch."""
    get_batch(db, batch_id)
    base = select(ImportValidationIssue).where(ImportValidationIssue.batch_id == batch_id, *visible_issue_clause())
    if severity:
        base = base.where(ImportValidationIssue.severity == severity)
    if code:
        base = base.where(ImportValidationIssue.code == code)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    order = case(SEVERITY_RANK, value=ImportValidationIssue.severity, else_=len(SEVERITY_RANK))
    rows = db.scalars(base.order_by(order, ImportValidationIssue.code, ImportValidationIssue.source_row, ImportValidationIssue.id).limit(page_size).offset((page - 1) * page_size)).all()
    code_rows = db.execute(
        select(ImportValidationIssue.code, ImportValidationIssue.severity, func.count(), func.min(ImportValidationIssue.message))
        .where(ImportValidationIssue.batch_id == batch_id, *visible_issue_clause()).group_by(ImportValidationIssue.code, ImportValidationIssue.severity)
    ).all()
    by_code = sorted(({"code": c, "severity": s, "count": n, "example": m} for c, s, n, m in code_rows), key=lambda x: (SEVERITY_RANK[x["severity"]], x["code"]))
    return {
        "total": total,
        "items": [{"id": i.id, "severity": i.severity, "code": i.code, "message": i.message, "sheet": i.sheet, "source_row": i.source_row, "field": i.field, "value": i.value} for i in rows],
        "counts": {"by_severity": _severity_counts(db, batch_id), "by_code": by_code},
    }


@router.post("/{batch_id}/confirm")
def confirm(batch_id: int, body: ConfirmBody, db: Session = Depends(get_db), settings: Settings = Depends(get_settings), sess: AppSession = Depends(current_session)):
    """Apply the reviewer's overlap and warning decisions before returning the updated batch."""
    b = get_batch(db, batch_id)
    service.confirm_batch(db, settings, b, body.overlap_mode, body.acknowledge_warnings, sess.email)
    db.refresh(b)
    return batch_out(db, b)


@router.post("/{batch_id}/cancel")
def cancel(batch_id: int, db: Session = Depends(get_db), sess: AppSession = Depends(current_session)):
    """Cancel a preview; confirmed data cannot be undone through this endpoint."""
    b = get_batch(db, batch_id)
    if b.status != "previewed":
        raise HTTPException(409, {"code": "batch_not_cancellable", "status": b.status})
    b.status = "cancelled"
    db.commit()
    audit(db, sess.email, "import_cancel", "import_batch", b.id)
    return batch_out(db, b)
