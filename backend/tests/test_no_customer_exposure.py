"""Customer information must never leave the server: not in APIs, previews, validation, reports or exports.

Customer values may still be read internally while importing (old files keep working), but nothing returns them.
"""
import csv
import io
import re
from datetime import date
from zipfile import ZipFile

import openpyxl
import pytest

from tests.conftest import COLUMNS, build_workbook, import_file, line, upload

SECRET = "ZZQ SECRET CUSTOMER TRADING"
SECRET_IC = "SUPERTECH GLOBAL JAFZA"
WORDS = re.compile(r"customer|intercompany", re.I)


def _assert_clean(text: str, where: str):
    assert SECRET.lower() not in text.lower() and SECRET_IC.lower() not in text.lower(), f"customer name leaked in {where}"
    assert not WORDS.search(text), f"customer/intercompany wording found in {where}"


def _sheet_text(content: bytes) -> str:
    wb = openpyxl.load_workbook(io.BytesIO(content))
    return " ".join(str(v) for ws in wb for row in ws.iter_rows(values_only=True) for v in row if v is not None) + " ".join(wb.sheetnames)


@pytest.fixture
def loaded(client, auth, workbook_path):
    main = [line(d=date(2026, 8, 3), customer=SECRET, taxable=1000, move="HO-INV-08-2026-1"),
            line(d=date(2026, 8, 4), customer=SECRET_IC, taxable=3000, move="HO-INV-08-2026-2"),
            line(d=date(2026, 8, 5), customer=SECRET, taxable=-200, cost=-150, qty=-1, move="HO-RINV-08-2026-1")]
    nt = [line(d=date(2026, 8, 4), customer=SECRET, taxable=700, cost=0, move="HOG-INV-08-2026-1")]
    build_workbook(workbook_path, main=main, nt=nt)
    up = upload(client, auth, workbook_path)
    assert up.status_code == 201, up.text
    client.preview_body = up.text
    client.validation_body = client.get(f"/api/imports/{up.json()['id']}/validation").text
    client.preview_get = client.get(f"/api/imports/{up.json()['id']}/preview").text
    done = client.post(f"/api/imports/{up.json()['id']}/confirm", json={"acknowledge_warnings": True}, headers=auth)
    assert done.status_code == 200, done.text
    client.confirm_body = done.text
    return client


def test_import_preview_validation_and_confirm_have_no_customer_data(loaded):
    for name in ("preview_body", "validation_body", "preview_get", "confirm_body"):
        _assert_clean(getattr(loaded, name), name)


def test_dashboard_and_analytics_have_no_customer_data(loaded):
    for url in ("/api/dashboard/summary", "/api/dashboard/sales-trend?granularity=day", "/api/filters/options",
                "/api/analytics/salespeople", "/api/analytics/products", "/api/analytics/brands",
                "/api/analytics/companies", "/api/imports/history"):
        r = loaded.get(url)
        assert r.status_code == 200, url
        _assert_clean(r.text, url)


def test_customer_analytics_is_unsupported(loaded):
    assert loaded.get("/api/analytics/customers").status_code == 404
    assert loaded.get("/api/reports/customer/export?format=csv").status_code == 404


def test_transactions_and_invoice_drilldown_have_no_customer_data(loaded):
    r = loaded.get("/api/transactions?page_size=100")
    assert r.status_code == 200
    _assert_clean(r.text, "transactions")
    first = r.json()["items"][0]
    assert not any("customer" in k or "intercompany" in k for k in first)
    inv = loaded.get("/api/transactions/invoice", params={"company": "SPT_NT", "number": "HOG-INV-08-2026-1"})
    assert inv.status_code == 200
    _assert_clean(inv.text, "invoice drawer")


def test_customer_filter_and_sort_parameters_are_gone(loaded):
    assert loaded.get("/api/transactions?sort=customer").status_code == 422
    everything = loaded.get("/api/transactions").json()["total"]
    # an unknown "customer" filter is ignored, it cannot be used to search or narrow by customer
    assert loaded.get("/api/transactions?customer=zzq").json()["total"] == everything
    # searching by a customer's name finds nothing
    assert loaded.get("/api/transactions?q=ZZQ").json()["total"] == 0


def test_report_catalog_and_every_export_have_no_customer_data(loaded):
    catalog = loaded.get("/api/reports/catalog").json()
    assert "customer" not in [c["kind"] for c in catalog]
    _assert_clean(str(catalog), "catalog")
    for c in catalog:
        csv_r = loaded.get(f"/api/reports/{c['kind']}/export?format=csv")
        assert csv_r.status_code == 200
        _assert_clean(csv_r.content.decode("utf-8-sig"), f"{c['kind']}.csv")
        xlsx_r = loaded.get(f"/api/reports/{c['kind']}/export?format=xlsx")
        assert xlsx_r.status_code == 200
        _assert_clean(_sheet_text(xlsx_r.content), f"{c['kind']}.xlsx")


def test_consolidated_workbook_and_zip_have_no_customer_data(loaded):
    _assert_clean(_sheet_text(loaded.get("/api/reports/consolidated.xlsx").content), "consolidated workbook")
    z = loaded.get("/api/reports/bundle.zip")
    with ZipFile(io.BytesIO(z.content)) as archive:
        for name in archive.namelist():
            assert "customer" not in name.lower()
            _assert_clean(_sheet_text(archive.read(name)), f"zip:{name}")


def test_transactions_csv_has_no_customer_column(loaded):
    rows = list(csv.reader(io.StringIO(loaded.get("/api/reports/transactions/export?format=csv").content.decode("utf-8-sig"))))
    assert not any("customer" in h.lower() for h in rows[0])


def test_sales_numbers_are_unchanged_by_removing_customers(loaded):
    s = loaded.get("/api/dashboard/summary").json()
    main = next(c for c in s["companies"] if c["code"] == "SPT_MAIN")
    assert main["net_sales"] == 3800 and "active_customers" not in main


def test_workbook_without_customer_column_still_imports(client, auth, workbook_path):
    header = [c for c in COLUMNS if c != "Customer"]
    build_workbook(workbook_path, main=[line(move="HO-INV-08-2026-1")[:1] + line(move="HO-INV-08-2026-1")[2:]], main_header=header)
    r = import_file(client, auth, workbook_path)
    assert r.status_code == 200, r.text
    _assert_clean(r.text, "import of file without customer column")
