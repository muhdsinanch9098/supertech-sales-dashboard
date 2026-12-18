from datetime import date

import pytest
from sqlalchemy import func, select

from app.models import ImportBatch, InvoiceLine, Invoice, ImportValidationIssue, Customer
from tests.conftest import build_workbook, import_file, line, upload


def codes(client, auth, bid):
    """Return distinct issue codes alongside the full validation response for count assertions."""
    j = client.get(f"/api/imports/{bid}/validation?page_size=200", headers=auth).json()
    return {c["code"] for c in j["counts"]["by_code"]}, j


def count_lines():
    """Count committed invoice lines independently of the import request's session."""
    from app.db import new_session

    with new_session() as db:
        return db.scalar(select(func.count()).select_from(InvoiceLine))


def test_returns_expenses_costs_and_duplicates_are_flagged(client, auth, workbook_path):
    main = [
        line(),
        line(move="HO-RINV-08-2026-0001", qty=-1, taxable=-500, cost=-400),
        line(customer="SUPERTECH GLOBAL JAFZA", move="HO-INV-08-2026-1002", taxable=2000, cost=1500),
        line(move="HO-INV-08-2026-1003", taxable=300, cost=0),                      # zero cost
        line(move="HO-INV-08-2026-1004", taxable=100, cost=150),                    # below cost
        line(move="HO-INV-08-2026-1005"), line(move="HO-INV-08-2026-1005"),         # identical rows
        line(customer="--------------", product="EXPENSE", category=None, brand=None, dept=None, move="HO-INV-08-2026-1006", taxable=0, cost=0),
    ]
    build_workbook(workbook_path, main=main)
    r = upload(client, auth, workbook_path)
    assert r.status_code == 201
    got, _ = codes(client, auth, r.json()["id"])
    assert {"NEGATIVE_RETURN", "ZERO_COST", "BELOW_COST", "DUPLICATE_IN_FILE", "EXPENSE_LINE"} <= got
    assert "POSSIBLE_INTERCOMPANY" not in got
    assert r.json()["can_confirm"] is True


def test_summary_sheets_are_never_imported_as_transactions(client, auth, workbook_path):
    build_workbook(workbook_path, main=[line(), line(move="HO-INV-08-2026-1002")])
    assert import_file(client, auth, workbook_path).status_code == 200
    from app.db import new_session

    with new_session() as db:
        assert db.scalar(select(func.count()).select_from(InvoiceLine)) == 2  # not 3: 'Overview' row ignored
        assert db.scalar(select(func.sum(InvoiceLine.taxable_amount))) == 2000


def test_identical_rows_are_kept_as_separate_lines_not_deleted(client, auth, workbook_path):
    build_workbook(workbook_path, main=[line(), line()])
    assert import_file(client, auth, workbook_path).json()["rows_imported"] == 2


def test_warnings_must_be_acknowledged(client, auth, workbook_path):
    build_workbook(workbook_path, main=[line(cost=0)])
    bid = upload(client, auth, workbook_path).json()["id"]
    r = client.post(f"/api/imports/{bid}/confirm", json={}, headers=auth)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "warnings_not_acknowledged"


def test_reupload_requires_explicit_overlap_choice_and_is_idempotent(client, auth, workbook_path):
    build_workbook(workbook_path, main=[line(), line(move="HO-INV-08-2026-1002")], nt=[line(move="HOG-INV-08-2026-1")])
    assert import_file(client, auth, workbook_path).json()["rows_imported"] == 3
    # same file again
    up = upload(client, auth, workbook_path).json()
    assert up["overlap"]["companies"]
    r = client.post(f"/api/imports/{up['id']}/confirm", json={"acknowledge_warnings": True}, headers=auth)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "overlap_confirmation_required"
    assert count_lines() == 3  # nothing changed yet
    r = client.post(f"/api/imports/{up['id']}/confirm", json={"acknowledge_warnings": True, "overlap_mode": "skip_existing"}, headers=auth)
    assert r.status_code == 200
    assert (r.json()["rows_imported"], r.json()["rows_skipped_existing"]) == (0, 3)
    assert count_lines() == 3
    # confirming the same batch again is harmless
    again = client.post(f"/api/imports/{up['id']}/confirm", json={"acknowledge_warnings": True, "overlap_mode": "skip_existing"}, headers=auth)
    assert again.status_code == 200 and count_lines() == 3


def test_partial_overlap_adds_only_new_lines_and_deletes_nothing(client, auth, workbook_path, tmp_path):
    build_workbook(workbook_path, main=[line(), line(move="HO-INV-08-2026-1002")])
    import_file(client, auth, workbook_path)
    second = tmp_path / "second.xlsx"
    build_workbook(second, main=[line(), line(move="HO-INV-08-2026-1002"), line(move="HO-INV-08-2026-1003", taxable=777)])
    r = import_file(client, auth, second, overlap_mode="skip_existing")
    assert (r.json()["rows_imported"], r.json()["rows_skipped_existing"]) == (1, 2)
    assert count_lines() == 3


def test_changed_lines_in_same_period_are_added_not_overwritten(client, auth, workbook_path, tmp_path):
    build_workbook(workbook_path, main=[line(taxable=1000)])
    import_file(client, auth, workbook_path)
    second = tmp_path / "corrected.xlsx"
    build_workbook(second, main=[line(taxable=1100)])  # same invoice, different amount
    up = upload(client, auth, second).json()
    assert up["overlap"]["companies"][0]["matching_existing_lines"] == 0 and up["overlap"]["companies"][0]["existing_lines_in_range"] == 1
    r = client.post(f"/api/imports/{up['id']}/confirm", json={"acknowledge_warnings": True, "overlap_mode": "skip_existing"}, headers=auth)
    assert r.json()["rows_imported"] == 1 and count_lines() == 2  # old line kept: nothing is deleted automatically


def test_invoice_header_groups_lines_and_extracts_number(client, auth, workbook_path):
    build_workbook(workbook_path, main=[line(move="HO-INV-08-2026-1001 (CPOI:17411)"), line(product="B", move="HO-INV-08-2026-1001 (CPOI:17411)")])
    import_file(client, auth, workbook_path)
    from app.db import new_session

    with new_session() as db:
        inv = db.scalars(select(Invoice)).all()
        assert len(inv) == 1 and inv[0].number == "HO-INV-08-2026-1001" and inv[0].note == "CPOI:17411"


@pytest.mark.parametrize("name,content", [("report.xls", b"PK\x03\x04"), ("report.xlsx", b"not a zip file"), ("evil.exe", b"PK\x03\x04")])
def test_bad_files_rejected(client, auth, name, content):
    r = client.post("/api/imports/upload", files={"file": (name, content, "application/octet-stream")}, headers=auth)
    assert r.status_code in (413, 415)


def test_corrupt_xlsx_is_blocking_not_a_crash(client, auth):
    r = client.post("/api/imports/upload", files={"file": ("x.xlsx", b"PK\x03\x04garbage", "application/octet-stream")}, headers=auth)
    assert r.status_code == 201 and r.json()["can_confirm"] is False
    assert client.post(f"/api/imports/{r.json()['id']}/confirm", json={"acknowledge_warnings": True}, headers=auth).status_code == 422


def test_missing_required_column_blocks_import(client, auth, workbook_path):
    header = [c for c in __import__("tests.conftest", fromlist=["COLUMNS"]).COLUMNS if c != "Taxable Amount"]
    build_workbook(workbook_path, main=[], main_header=header)
    r = upload(client, auth, workbook_path).json()
    assert r["can_confirm"] is False and r["blocking_errors"]


def test_invalid_rows_are_rejected_but_good_rows_import(client, auth, workbook_path):
    bad_date = line(); bad_date[0] = "not a date"
    bad_num = line(move="HO-INV-08-2026-1002"); bad_num[13] = "abc"
    missing_customer = line(move="HO-INV-08-2026-1003", customer=None)
    build_workbook(workbook_path, main=[line(), bad_date, bad_num, missing_customer])
    up = upload(client, auth, workbook_path).json()
    assert up["rows_rejected"] == 3
    got, _ = codes(client, auth, up["id"])
    assert {"INVALID_DATE", "INVALID_NUMBER", "MISSING_REQUIRED"} <= got
    r = client.post(f"/api/imports/{up['id']}/confirm", json={"acknowledge_warnings": True}, headers=auth).json()
    assert r["rows_imported"] == 1 and r["rows_rejected"] == 3


def test_failed_import_rolls_back_everything(client, auth, workbook_path, monkeypatch):
    build_workbook(workbook_path, main=[line(), line(move="HO-INV-08-2026-1002"), line(move="HO-INV-08-2026-1003")])
    bid = upload(client, auth, workbook_path).json()["id"]
    from app.importing import service

    calls = {"n": 0}
    real = service._get_salesperson

    def boom(*a, **k):
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("disk full")
        return real(*a, **k)

    monkeypatch.setattr(service, "_get_salesperson", boom)
    r = client.post(f"/api/imports/{bid}/confirm", json={"acknowledge_warnings": True}, headers=auth)
    assert r.status_code == 500 and "disk full" not in r.text
    assert count_lines() == 0
    assert client.get(f"/api/imports/{bid}", headers=auth).json()["status"] == "failed"


def test_report_view_reconciliation_flags_wrong_stated_total(client, auth, workbook_path):
    rv = [[None, "NAME", "SPT MAIN ", "SPT GLOBAL", "SPT NT", "TOTAL"],
          [None, "JAMAL", 1000, 0, 0, 1000], [None, "ANAND", 1000, 0, 0, 1000], [None, "TOTAL", 2000, 0, None, 1000]]
    build_workbook(workbook_path, main=[line(), line(sp="Anand", move="HO-INV-08-2026-1002")], report_view=rv)
    up = upload(client, auth, workbook_path).json()
    got, j = codes(client, auth, up["id"])
    assert "RECONCILIATION_STATED_TOTAL" in got


def test_spt_global_shown_as_incomplete_never_imported(client, auth, workbook_path):
    rv = [[None, "NAME", "SPT MAIN ", "SPT GLOBAL", "SPT NT", "TOTAL"], [None, "JAMAL", 1000, 500, 0, 1500], [None, "TOTAL", 1000, 500, 0, 1500]]
    build_workbook(workbook_path, main=[line()], report_view=rv)
    up = upload(client, auth, workbook_path).json()
    got, _ = codes(client, auth, up["id"])
    assert "GLOBAL_INCOMPLETE" in got
    assert any(c["code"] == "SPT_GLOBAL" and c["detail_status"] == "incomplete" for c in client.get("/api/filters/options").json()["companies"])


def test_import_history_and_audit(client, auth, workbook_path):
    build_workbook(workbook_path, main=[line()])
    import_file(client, auth, workbook_path)
    h = client.get("/api/imports/history").json()
    assert h["total"] == 1 and h["items"][0]["status"] == "confirmed" and h["items"][0]["uploaded_by"] == "boss@example.com"
    from app.db import new_session
    from app.models import AuditLog

    with new_session() as db:
        actions = {a.action for a in db.scalars(select(AuditLog))}
    assert {"import_upload", "import_confirm"} <= actions


def test_cancel_batch(client, auth, workbook_path):
    build_workbook(workbook_path, main=[line()])
    bid = upload(client, auth, workbook_path).json()["id"]
    assert client.post(f"/api/imports/{bid}/cancel", headers=auth).json()["status"] == "cancelled"
    assert client.post(f"/api/imports/{bid}/confirm", json={"acknowledge_warnings": True}, headers=auth).status_code == 409
