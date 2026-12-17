from __future__ import annotations

from datetime import date
from io import BytesIO
from typing import Annotated, Literal
from zipfile import ZipFile

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session

from app import reports
from app.config import Settings, get_settings
from app.db import get_db
from app.models import AppSession
from app.repositories.filters import LineFilters, filters_dep
from app.security import PROTECTED, audit, current_session

router = APIRouter(prefix="/api/reports", tags=["reports"], dependencies=PROTECTED)
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/catalog")
def catalog():
    """Expose the report definitions in their display and workbook order."""
    return reports.CATALOG


def _export_headers(filename: str) -> dict[str, str]:
    """Mark a report as a download and prevent caching of sales data."""
    return {"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"}


def _audit_export(db: Session, sess: AppSession, kind: str, fmt: str, f: LineFilters) -> None:
    """Record the report selection with JSON-safe filter values."""
    filters = {k: v.isoformat() if isinstance(v, date) else v for k, v in f.as_dict().items()}
    audit(db, sess.email, "export", "report", kind, format=fmt, filters=filters)


@router.get("/consolidated.xlsx")
def export_consolidated(
    f: LineFilters = Depends(filters_dep),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    sess: AppSession = Depends(current_session),
):
    """Download a single workbook with one sheet per catalog report."""
    content = reports.consolidated_xlsx(db, settings, f)
    _audit_export(db, sess, "all", "xlsx", f)
    return Response(content, media_type=XLSX_MEDIA_TYPE, headers=_export_headers(f"supertech_reports_{date.today():%Y%m%d}.xlsx"))


@router.get("/bundle.zip")
def export_bundle(
    f: LineFilters = Depends(filters_dep),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    sess: AppSession = Depends(current_session),
):
    """Package the individual workbooks together without changing their filenames or contents."""
    stamp = date.today().strftime("%Y%m%d")
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        for report in reports.CATALOG:
            name, header, rows = reports.build_report(db, settings, report["kind"], f)
            archive.writestr(f"supertech_{name}_{stamp}.xlsx", reports.to_xlsx(name, header, rows))
    _audit_export(db, sess, "all", "zip", f)
    return Response(out.getvalue(), media_type="application/zip", headers=_export_headers(f"supertech_reports_{stamp}.zip"))


@router.get("/{kind}/export")
def export(
    kind: str,
    format: Annotated[Literal["csv", "xlsx"], Query()] = "csv",
    f: LineFilters = Depends(filters_dep),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    sess: AppSession = Depends(current_session),
):
    """Download one filtered catalog report as CSV or Excel."""
    if kind not in {c["kind"] for c in reports.CATALOG}:
        raise HTTPException(404, "Unknown report")
    name, header, rows = reports.build_report(db, settings, kind, f)
    _audit_export(db, sess, kind, format, f)
    filename = f"supertech_{name}_{date.today():%Y%m%d}.{format}"
    headers = _export_headers(filename)
    if format == "csv":
        return StreamingResponse(reports.to_csv(header, rows), media_type="text/csv; charset=utf-8", headers=headers)
    return Response(reports.to_xlsx(name, header, rows), media_type=XLSX_MEDIA_TYPE, headers=headers)
