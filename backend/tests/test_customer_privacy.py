"""Customer details must never leave the server: not in API responses, import previews, validation, reports or exports."""
import io
import json
from datetime import date
from zipfile import ZipFile

import openpyxl
import pytest

from tests.conftest import COLUMNS, build_workbook, import_file, line, upload

SECRET = "SECRETCUSTOMERNAME"
SECRET2 = "SUPERTECH GLOBAL JAFZA"  # a name that used to be flagged as intercompany
CUSTOMER_WORDS = ("customer", "intercompany", SECRET.lower(), "supertech global")


def _no_customer_text(text: str):
    low = text.lower()
    for w in CUSTOMER_WORDS:
        assert w not in low, f"found {w!r} in: {low[:300]}"


@pytest.fixture
def loaded(client, auth, workbook_path):
    main = [line(customer=SECRET, move="HO-INV-08-2026-1", taxable=1000), line(customer=SECRET2, move="HO-INV-08-2026-2", taxable=2000),
            line(customer=SECRET, move="HO-RINV-08-2026-1", qty=-1, taxable=-100, cost=-80)]
    nt = [line(customer=SECRET, move="HOG-INV-08-2026-1", taxable=700, cost=0)]
    build_workbook(workbook_path, main=main, nt=nt)
    assert import_file(client, auth, workbook_path).status_code == 200
    return client


def test_dashboard_and_trend_have_no_customer_fields(loaded):
    for url in ("/api/dashboard/summary", "/api/dashboard/sales-trend?granularity=day", "/api/filters/options"):
        _no_customer_text(loaded.get(url).text)
    s = loaded.get("/api/dashboard/summary").json()
    assert not any(k for c in s["companies"] for k in c if "customer" in k or "intercompany" in k)
    assert not any("customer" in w["code"].lower() or "intercompany" in w["code"].lower() for w in s["warnings"])


def test_customer_analytics_dimension_is_404(loaded):
    assert loaded.get("/api/analytics/customers").status_code == 404
    for dim in ("salespeople", "products", "brands", "companies"):
        r = loaded.get(f"/api/analytics/{dim}")
        assert r.status_code == 200
        _no_customer_text(r.text)


def test_transactions_and_invoice_have_no_customer(loaded):
    t = loaded.get("/api/transactions")
    _no_customer_text(t.text)
    assert t.json()["total"] == 4
    inv = loaded.get("/api/transactions/invoice", params={"company": "SPT_MAIN", "number": "HO-INV-08-2026-1"})
    assert inv.status_code == 200
    _no_customer_text(inv.text)


def test_customer_filter_and_sort_are_not_supported(loaded):
    assert loaded.get("/api/transactions?customer=" + SECRET).json()["total"] == 4  # ignored, not applied
    assert loaded.get("/api/transactions?q=" + SECRET).json()["total"] == 0  # search cannot reach customer names
    assert loaded.get("/api/transactions?sort=customer").status_code == 422


def test_reports_catalog_and_every_export_have_no_customer(loaded):
    catalog = loaded.get("/api/reports/catalog").json()
    assert "customer" not in {c["kind"] for c in catalog}
    _no_customer_text(json.dumps(catalog))
    assert loaded.get("/api/reports/customer/export?format=csv").status_code == 404
    for c in catalog:
        for fmt in ("csv", "xlsx"):
            r = loaded.get(f"/api/reports/{c['kind']}/export?format={fmt}")
            assert r.status_code == 200
            if fmt == "csv":
                _no_customer_text(r.content.decode("utf-8-sig"))
            else:
                _no_customer_text(_dump_workbook(r.content))


def _dump_workbook(content: bytes) -> str:
    wb = openpyxl.load_workbook(io.BytesIO(content))
    return "\n".join(" | ".join(str(v) for v in row) for ws in wb for row in ws.values) + "\n".join(wb.sheetnames)


def test_consolidated_workbook_and_zip_have_no_customer(loaded):
    _no_customer_text(_dump_workbook(loaded.get("/api/reports/consolidated.xlsx").content))
    z = loaded.get("/api/reports/bundle.zip")
    with ZipFile(io.BytesIO(z.content)) as archive:
        for name in archive.namelist():
            assert "customer" not in name.lower()
            _no_customer_text(_dump_workbook(archive.read(name)))


def test_import_preview_and_validation_have_no_customer(client, auth, workbook_path):
    blank = line(customer=None, move="HO-INV-08-2026-2")
    long_name = line(customer="X" * 400, move="HO-INV-08-2026-3")
    build_workbook(workbook_path, main=[line(customer=SECRET, move="HO-INV-08-2026-1"), blank, long_name,
                                        line(customer=SECRET2, move="HO-INV-08-2026-4")])
    r = upload(client, auth, workbook_path)
    assert r.status_code == 201
    body = r.json()
    _no_customer_text(r.text)
    assert body["rows_rejected"] == 0 and body["can_confirm"] is True  # a blank customer is not an error any more
    bid = body["id"]
    for url in (f"/api/imports/{bid}", f"/api/imports/{bid}/preview", f"/api/imports/{bid}/validation", "/api/imports/history"):
        _no_customer_text(client.get(url).text)


def test_old_import_records_with_customer_data_are_hidden(client, auth, workbook_path):
    """Batches stored before this change still hold customer columns, samples and issues; they must stay hidden."""
    from app.db import new_session
    from app.models import ImportBatch, ImportValidationIssue

    build_workbook(workbook_path, main=[line()])
    bid = upload(client, auth, workbook_path).json()["id"]
    with new_session() as db:
        b = db.get(ImportBatch, bid)
        b.summary = {**b.summary, "sheets": [{"name": "SPT Main", "columns": COLUMNS, "missing_columns": ["Customer"], "rows": 1,
                                              "sample_rows": [{"row": 2, "values": {"Customer": SECRET, "Product": "LAPTOP A"}}]}]}
        db.add_all([
            ImportValidationIssue(batch_id=bid, severity="info", code="POSSIBLE_INTERCOMPANY", message=f"{SECRET2} is possible", sheet="SPT Main", source_row=2, field="Customer", value=SECRET2),
            ImportValidationIssue(batch_id=bid, severity="error", code="MISSING_REQUIRED", message="Customer is empty.", sheet="SPT Main", source_row=3, field="Customer"),
            ImportValidationIssue(batch_id=bid, severity="warning", code="CUSTOMER_COLUMN_MISSING", message="No Customer column", sheet="SPT Main"),
        ])
        db.commit()
    for url in (f"/api/imports/{bid}/preview", f"/api/imports/{bid}/validation", f"/api/imports/{bid}"):
        _no_customer_text(client.get(url).text)
    ic = client.get(f"/api/imports/{bid}").json()["issue_counts"]
    assert ic["error"] == 0


def test_sheet_without_customer_column_still_imports(client, auth, workbook_path):
    header = [c for c in COLUMNS if c != "Customer"]
    rows = [r[:1] + r[2:] for r in (line(move="HO-INV-08-2026-1"), line(move="HO-INV-08-2026-2", taxable=500))]
    build_workbook(workbook_path, main=rows, main_header=header)
    r = import_file(client, auth, workbook_path)
    assert r.status_code == 200 and r.json()["rows_imported"] == 2
    _no_customer_text(client.get("/api/dashboard/summary").text)
    _no_customer_text(client.get(f"/api/imports/{r.json()['id']}/validation").text)
