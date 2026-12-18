import csv
import io
from zipfile import ZipFile

import openpyxl
import pytest

from app.reports import safe_cell
from tests.conftest import build_workbook, import_file, line


@pytest.mark.parametrize("raw", ["=SUM(A1)", "+1+1", "-2+3", "@cmd", "\t=x", "\r=x"])
def test_formula_prefixes_are_neutralised(raw):
    assert safe_cell(raw).startswith("'")


def test_normal_values_untouched():
    assert safe_cell("ACME") == "ACME" and safe_cell(-5) == -5 and safe_cell(None) is None


@pytest.fixture
def loaded(client, auth, workbook_path):
    main = [line(customer="=HYPERLINK(\"http://evil\",\"x\")", sp="Jamal"),
            line(customer="Normal Co", move="HO-INV-08-2026-2", taxable=50),
            line(customer="Normal Co", move="HO-RINV-08-2026-1", qty=-1, taxable=-20, cost=-10)]
    build_workbook(workbook_path, main=main)
    import_file(client, auth, workbook_path)
    return client


def test_csv_export_neutralises_formula_text(loaded):
    r = loaded.get("/api/reports/transactions/export?format=csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    customers = [x[3] for x in rows[1:]]
    assert "'=HYPERLINK(\"http://evil\",\"x\")" in customers
    assert not any(c.startswith("=") for c in customers)


def test_xlsx_export_has_no_formula_cells(loaded):
    r = loaded.get("/api/reports/transactions/export?format=xlsx")
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    for row in wb.active.iter_rows():
        for c in row:
            assert c.data_type != "f", f"formula found at {c.coordinate}"


def test_export_respects_filters(loaded):
    rows = list(csv.reader(io.StringIO(loaded.get("/api/reports/transactions/export?format=csv&customer=normal").content.decode("utf-8-sig"))))
    assert len(rows) == 1 + 2 and all("Normal" in r[3] for r in rows[1:])
    returns = list(csv.reader(io.StringIO(loaded.get("/api/reports/returns/export?format=csv").content.decode("utf-8-sig"))))
    assert len(returns) == 2 and returns[1][14] == "return"


def test_all_report_kinds_export(loaded):
    kinds = [c["kind"] for c in loaded.get("/api/reports/catalog").json()]
    assert set(kinds) == {"transactions", "sales", "salesperson", "product", "customer", "company", "returns", "data_quality"}
    for k in kinds:
        for fmt in ("csv", "xlsx"):
            assert loaded.get(f"/api/reports/{k}/export?format={fmt}").status_code == 200


def test_consolidated_workbook_matches_individual_reports(loaded):
    query = "customer=Normal"
    response = loaded.get(f"/api/reports/consolidated.xlsx?{query}")
    assert response.status_code == 200 and '.xlsx"' in response.headers["content-disposition"]
    workbook = openpyxl.load_workbook(io.BytesIO(response.content))
    catalog = loaded.get("/api/reports/catalog").json()
    assert workbook.sheetnames == [report["title"] for report in catalog]
    for report in catalog:
        single = loaded.get(f"/api/reports/{report['kind']}/export?format=xlsx&{query}")
        expected = openpyxl.load_workbook(io.BytesIO(single.content)).active
        assert list(workbook[report["title"]].values) == list(expected.values)


def test_company_report_marks_cost_incomplete_text(loaded):
    text = loaded.get("/api/reports/company/export?format=csv").content.decode("utf-8-sig")
    assert "SPT Main" in text


def test_zip_contains_each_filtered_excel_report(loaded):
    query = "customer=Normal"
    response = loaded.get(f"/api/reports/bundle.zip?{query}")
    assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
    catalog = loaded.get("/api/reports/catalog").json()
    with ZipFile(io.BytesIO(response.content)) as archive:
        assert len(archive.namelist()) == len(catalog)
        for report in catalog:
            single = loaded.get(f"/api/reports/{report['kind']}/export?format=xlsx&{query}")
            filename = single.headers["content-disposition"].split('"')[1]
            actual = openpyxl.load_workbook(io.BytesIO(archive.read(filename))).active
            expected = openpyxl.load_workbook(io.BytesIO(single.content)).active
            assert actual.title == expected.title and list(actual.values) == list(expected.values)


def test_unknown_report_and_bad_format(loaded):
    assert loaded.get("/api/reports/bogus/export").status_code == 404
    assert loaded.get("/api/reports/transactions/export?format=pdf").status_code == 422


def test_export_is_audited(loaded):
    loaded.get("/api/reports/sales/export?format=csv")
    from sqlalchemy import select
    from app.db import new_session
    from app.models import AuditLog

    with new_session() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == "export")) is not None


def test_excel_columns_are_wide_enough_and_header_is_frozen(client, auth, workbook_path):
    """Exports must open readable: long names are not cut off and the header row stays visible."""
    import io

    import openpyxl

    build_workbook(workbook_path, main=[line(customer="A VERY LONG CUSTOMER NAME TRADING COMPANY LLC", taxable=500)])
    assert import_file(client, auth, workbook_path).status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(client.get("/api/reports/customer/export?format=xlsx").content))
    ws = wb.active
    assert ws.freeze_panes == "A2"
    assert ws.column_dimensions["A"].width >= 40
    assert all(ws.column_dimensions[c].width >= 10 for c in "BCD")
