"""A sheet without a Customer column (names withheld on purpose) is imported, but never shows made-up customer figures."""
from datetime import date

from app.domain.normalize import NO_CUSTOMER
from tests.conftest import COLUMNS, build_workbook, import_file, line, upload

HEADER = [c for c in COLUMNS if c != "Customer"]


def _without_customer(row):
    return row[:1] + row[2:]


def _load(client, auth, path):
    main = [_without_customer(line(d=date(2026, 8, 3), taxable=1000, move="HO-INV-08-2026-1")),
            _without_customer(line(d=date(2026, 8, 4), taxable=3000, move="HO-INV-08-2026-2", customer="SUPERTECH GLOBAL JAFZA"))]
    nt = [line(d=date(2026, 8, 4), customer="NAMED CUSTOMER", taxable=700, cost=0, move="HOG-INV-08-2026-1")]
    build_workbook(path, main=main, nt=nt, main_header=HEADER)
    r = import_file(client, auth, path)
    assert r.status_code == 200, r.text


def test_preview_warns_but_does_not_block(client, auth, workbook_path):
    main = [_without_customer(line(move="HO-INV-08-2026-1"))]
    build_workbook(workbook_path, main=main, main_header=HEADER)
    r = upload(client, auth, workbook_path)
    assert r.status_code == 201, r.text
    body = r.json()
    assert not body.get("blocking_errors")
    v = client.get(f"/api/imports/{body['id']}/validation").json()
    assert any(i["code"] == "CUSTOMER_COLUMN_MISSING" for i in v["items"])


def test_missing_customer_is_reported_not_counted(client, auth, workbook_path):
    _load(client, auth, workbook_path)
    s = client.get("/api/dashboard/summary").json()
    main = next(c for c in s["companies"] if c["code"] == "SPT_MAIN")
    nt = next(c for c in s["companies"] if c["code"] == "SPT_NT")
    assert main["customer_data"] == "missing" and main["active_customers"] is None
    assert main["net_sales"] == 4000 and main["intercompany_sales"] == 0
    assert nt["customer_data"] == "available" and nt["active_customers"] == 1
    assert any(w["code"] == "CUSTOMER_MISSING" for w in s["warnings"])


def test_placeholder_never_appears_in_customer_ranking(client, auth, workbook_path):
    _load(client, auth, workbook_path)
    items = client.get("/api/analytics/customers").json()["items"]
    assert [i["label"] for i in items] == ["NAMED CUSTOMER"]
    assert NO_CUSTOMER not in str(items)
    # other rankings are unaffected: both Main lines still count toward salespeople
    assert sum(i["net_sales"] for i in client.get("/api/analytics/salespeople").json()["items"]) == 4700
