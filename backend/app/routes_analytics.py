"""Thin routes: dashboard + analytics. All logic lives in repositories/analytics.py."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.repositories import analytics
from app.repositories.filters import LineFilters, filters_dep
from app.security import PROTECTED

router = APIRouter(prefix="/api", tags=["analytics"], dependencies=PROTECTED)


@router.get("/filters/options")
def filter_options(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    """List selectable dimensions and the date range represented by imported data."""
    return analytics.filter_options(db, settings)


@router.get("/dashboard/summary")
def dashboard_summary(f: LineFilters = Depends(filters_dep), db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    """Combine filtered company metrics with import context and data-quality warnings."""
    companies = analytics.company_summaries(db, f, settings)
    last = analytics.last_import(db)
    return {
        "data_range": analytics.data_range(db),
        "last_import": last,
        "companies": companies,
        "combined": analytics.combined_summary(db, f, settings),
        "comparison": analytics.comparison(db, f, companies),
        "warnings": analytics.build_warnings(db, companies, settings, last),
    }


@router.get("/dashboard/sales-trend")
def sales_trend(
    granularity: Annotated[Literal["day", "week", "month"], Query()] = "day",
    f: LineFilters = Depends(filters_dep),
    db: Session = Depends(get_db),
):
    """Bucket filtered sales by period without merging companies."""
    return analytics.trend(db, f, granularity)


@router.get("/analytics/{dim}")
def analytics_breakdown(
    dim: str,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    sort: Annotated[Literal["net_sales", "units", "profit"], Query()] = "net_sales",
    f: LineFilters = Depends(filters_dep),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Return a ranked page for a supported dimension using the requested filters."""
    if dim not in analytics.DIMENSIONS:
        raise HTTPException(404, "Unknown analytics dimension")
    return analytics.breakdown(db, f, dim, settings, limit=limit, offset=offset, sort=sort, q=f.q)
