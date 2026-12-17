"""SQLAlchemy 2.x models. Portable across PostgreSQL (production) and SQLite (fast tests)."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

MONEY = Numeric(16, 4)
QTY = Numeric(14, 3)
PCT = Numeric(12, 4)


def utcnow() -> datetime:
    """Use timezone-aware UTC for persisted session, audit and import timestamps."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)  # SPT_MAIN, SPT_NT, SPT_GLOBAL
    name: Mapped[str] = mapped_column(String(100))
    # 'complete' = transaction detail is available; 'incomplete' = no confirmed detail source
    detail_status: Mapped[str] = mapped_column(String(20), default="complete")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    normalized_name: Mapped[str] = mapped_column(String(300), unique=True)
    is_intercompany: Mapped[bool] = mapped_column(Boolean, default=False)  # "possible" intercompany


class Brand(Base):
    __tablename__ = "brands"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(2000), unique=True)
    brand_id: Mapped[int | None] = mapped_column(ForeignKey("brands.id"), nullable=True)


class Salesperson(Base):
    __tablename__ = "salespersons"
    id: Mapped[int] = mapped_column(primary_key=True)
    normalized_name: Mapped[str] = mapped_column(String(100), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    is_store: Mapped[bool] = mapped_column(Boolean, default=False)  # "Store" is not an employee


class ImportBatch(Base):
    __tablename__ = "import_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(300))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    size_bytes: Mapped[int] = mapped_column(Integer)
    stored_path: Mapped[str] = mapped_column(String(500))
    uploaded_by: Mapped[str] = mapped_column(String(320))
    # previewed -> confirmed | cancelled | failed
    status: Mapped[str] = mapped_column(String(20), default="previewed", index=True)
    overlap_mode: Mapped[str | None] = mapped_column(String(30), nullable=True)
    date_min: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_max: Mapped[date | None] = mapped_column(Date, nullable=True)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # sheets, samples, counts
    rows_total: Mapped[int] = mapped_column(Integer, default=0)
    rows_imported: Mapped[int] = mapped_column(Integer, default=0)
    rows_skipped_existing: Mapped[int] = mapped_column(Integer, default=0)
    rows_rejected: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_by: Mapped[str | None] = mapped_column(String(320), nullable=True)

    issues: Mapped[list["ImportValidationIssue"]] = relationship(back_populates="batch", cascade="all, delete-orphan")


class ImportValidationIssue(Base):
    __tablename__ = "import_validation_issues"
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("import_batches.id", ondelete="CASCADE"), index=True)
    severity: Mapped[str] = mapped_column(String(10))  # error | warning | info
    code: Mapped[str] = mapped_column(String(40), index=True)
    message: Mapped[str] = mapped_column(Text)
    sheet: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    field: Mapped[str | None] = mapped_column(String(100), nullable=True)
    value: Mapped[str | None] = mapped_column(String(500), nullable=True)

    batch: Mapped[ImportBatch] = relationship(back_populates="issues")
    __table_args__ = (Index("ix_issue_batch_sheet_row", "batch_id", "sheet", "source_row"),)


class Invoice(Base):
    __tablename__ = "invoices"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    number: Mapped[str] = mapped_column(String(80))  # e.g. HO-INV-08-2026-8931
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)  # text in brackets after the number
    invoice_date: Mapped[date] = mapped_column(Date)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    is_return: Mapped[bool] = mapped_column(Boolean, default=False)
    import_batch_id: Mapped[int] = mapped_column(ForeignKey("import_batches.id"))
    __table_args__ = (UniqueConstraint("company_id", "number", name="uq_invoice_company_number"),)


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id"), nullable=True, index=True)
    import_batch_id: Mapped[int] = mapped_column(ForeignKey("import_batches.id"), index=True)
    # Idempotency key: hash of the business fields + occurrence number of identical rows in a file.
    line_key: Mapped[str] = mapped_column(String(64))
    source_sheet: Mapped[str] = mapped_column(String(100))
    source_row: Mapped[int] = mapped_column(Integer)

    line_type: Mapped[str] = mapped_column(String(10), index=True)  # sale | return | expense
    invoice_date: Mapped[date] = mapped_column(Date, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    brand_id: Mapped[int | None] = mapped_column(ForeignKey("brands.id"), nullable=True, index=True)
    salesperson_id: Mapped[int] = mapped_column(ForeignKey("salespersons.id"), index=True)
    category: Mapped[str | None] = mapped_column(String(200), nullable=True)
    department: Mapped[str | None] = mapped_column(String(200), nullable=True)
    move: Mapped[str | None] = mapped_column(String(200), nullable=True)  # raw "Move" cell
    so_reference: Mapped[str | None] = mapped_column(Text, nullable=True)

    qty: Mapped[Decimal] = mapped_column(QTY)
    product_cost: Mapped[Decimal] = mapped_column(MONEY)
    sold_cost: Mapped[Decimal] = mapped_column(MONEY)
    total_sold_cost: Mapped[Decimal] = mapped_column(MONEY)
    taxable_amount: Mapped[Decimal] = mapped_column(MONEY)
    cost: Mapped[Decimal] = mapped_column(MONEY)
    # Source fields preserved exactly as supplied (never recomputed):
    company_profit_source: Mapped[Decimal] = mapped_column(MONEY)
    company_profit_pct_source: Mapped[Decimal | None] = mapped_column(PCT, nullable=True)
    # 'present' = a non-zero Cost exists; 'missing' = zero/absent. Not an accounting verification.
    cost_status: Mapped[str] = mapped_column(String(10), index=True)

    __table_args__ = (
        UniqueConstraint("company_id", "line_key", name="uq_line_company_key"),
        Index("ix_line_company_date", "company_id", "invoice_date"),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    actor: Mapped[str | None] = mapped_column(String(320), nullable=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity: Mapped[str | None] = mapped_column(String(60), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class AppSession(Base):
    """Server-side login session. The browser only holds a random token; we store its SHA-256."""

    __tablename__ = "app_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    email: Mapped[str] = mapped_column(String(320))
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    picture: Mapped[str | None] = mapped_column(String(500), nullable=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
