"""Test fixtures. Defaults to a throw-away SQLite file; set TEST_DATABASE_URL to run against PostgreSQL."""
import os
import tempfile
from datetime import date
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="supertech-tests-")
os.environ.update({
    "APP_ENV": "test", "SECRET_KEY": "test-secret", "COOKIE_SECURE": "false",
    "GOOGLE_CLIENT_ID": "test-client-id", "GOOGLE_CLIENT_SECRET": "test-secret",
    "ALLOWED_EMAILS": "boss@example.com", "UPLOAD_DIR": str(Path(_tmp) / "uploads"),
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_tmp}/test.db"),
})

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app import auth_routes
from app.config import get_settings
from app.db import get_engine, new_session, reset_engine
from app.main import app
from app.models import Base
from app.security import create_session

COLUMNS = ["Date", "Customer", "Product", "Category", "Brand", "Department", "Sales Person", "Move", "SO Reference",
           "Qty", "Product Cost", "Sold Cost", "Total Sold Cost", "Taxable Amount", "Cost", "Company Profit", "Company Profit Percentage"]


def line(d=date(2026, 8, 3), customer="ACME TRADING", product="LAPTOP A", category="LAPTOP", brand="LENOVO", dept="THINKPAD",
         sp="Jamal", move="HO-INV-08-2026-1001", so="HO-SO-1", qty=1, taxable=1000, cost=800, pct=None):
    """Build a workbook row in source-column order; callers override only the fields under test."""
    return [d, customer, product, category, brand, dept, sp, move, so, qty, cost, cost, cost * qty, taxable, cost, taxable - cost, pct if pct is not None else 0]


def build_workbook(path: Path, main=None, nt=None, report_view=None, extra_sheets=(), main_header=COLUMNS):
    """Write a realistic workbook, including an overview that must not become invoice lines."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    if main is not None:
        ws = wb.create_sheet("SPT Main")
        ws.append(main_header)
        for r in main:
            ws.append(r)
            for c in ws[ws.max_row]:  # text that starts with '=' must stay text, not become a real formula
                if isinstance(c.value, str) and c.value.startswith("="):
                    c.data_type = "s"
    if nt is not None:
        ws = wb.create_sheet("SPT NT")
        ws.append(COLUMNS)
        for r in nt:
            ws.append(r)
    ov = wb.create_sheet("Overview")
    ov.append(["Name", "Total Revenue"])
    ov.append(["Jamal", 99999999])  # must never be imported
    if report_view:
        rv = wb.create_sheet("Report View")
        for r in report_view:
            rv.append(r)
    for n in extra_sheets:
        wb.create_sheet(n)
    wb.save(path)
    return path


@pytest.fixture(autouse=True)
def fresh_db():
    """Isolate each test's database schema and FastAPI dependency overrides."""
    get_settings.cache_clear()
    reset_engine()
    eng = get_engine()
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield
    app.dependency_overrides.clear()
    Base.metadata.drop_all(eng)
    reset_engine()


@pytest.fixture
def settings():
    """Use the same cached settings object as the application under test."""
    return get_settings()


@pytest.fixture
def client():
    """Enter the ASGI lifespan so tests exercise the normal startup sequence."""
    with TestClient(app) as c:
        yield c


def login(client: TestClient, email="boss@example.com") -> dict:
    """Install a real session cookie and obtain the matching CSRF header without contacting Google."""
    s = get_settings()
    with new_session() as db:
        token = create_session(db, s, email, "Boss", None)
    client.cookies.set(s.session_cookie_name, token)
    return {"X-CSRF-Token": client.get("/api/auth/me").json()["csrf_token"]}


@pytest.fixture
def auth(client):
    """Authenticate the shared client and supply headers for protected writes."""
    return login(client)


@pytest.fixture
def workbook_path(tmp_path):
    """Keep generated workbook inputs isolated from real uploads."""
    return tmp_path / "report.xlsx"


def upload(client, auth, path: Path, name="report.xlsx"):
    """Submit a multipart workbook without confirming its preview."""
    with open(path, "rb") as fh:
        return client.post("/api/imports/upload", files={"file": (name, fh, "application/octet-stream")}, headers=auth)


def import_file(client, auth, path: Path, overlap_mode=None):
    """Create a preview and submit confirmation with warnings acknowledged."""
    r = upload(client, auth, path)
    assert r.status_code == 201, r.text
    bid = r.json()["id"]
    body = {"acknowledge_warnings": True}
    if overlap_mode:
        body["overlap_mode"] = overlap_mode
    return client.post(f"/api/imports/{bid}/confirm", json=body, headers=auth)
