from datetime import date

import pytest

from tests.conftest import build_workbook, import_file, line


@pytest.fixture
def loaded(client, auth, workbook_path):
    """Main: 3 sales (+ return + intercompany); NT: costs all zero (as in the real workbook)."""
    main = [
        line(d=date(2026, 8, 3), sp="Jamal", taxable=1000, cost=800, move="HO-INV-08-2026-1"),
        line(d=date(2026, 8, 4), sp="Anand", taxable=3000, cost=2000, move="HO-INV-08-2026-2", brand="DELL", product="LAPTOP B"),
        line(d=date(2026, 8, 5), sp="Store", taxable=500, cost=0, move="HO-INV-08-2026-3"),                       # no cost
        line(d=date(2026, 8, 6), sp="Jamal", taxable=-200, cost=-150, qty=-1, move="HO-RINV-08-2026-1"),          # return
        line(d=date(2026, 8, 10), sp="Jamal", customer="SUPERTECH GLOBAL JAFZA", taxable=4000, cost=3900, move="HO-INV-08-2026-4"),
    ]
    nt = [line(d=date(2026, 8, 4), sp="Jamal", taxable=700, cost=0, move="HOG-INV-08-2026-1"),
          line(d=date(2026, 8, 12), sp="Rashidtc", taxable=300, cost=0, move="HOG-INV-08-2026-2")]
    build_workbook(workbook_path, main=main, nt=nt)
    assert import_file(client, auth, workbook_path).status_code == 200
    return client


def comp(summary, code):
    return next(c for c in summary["companies"] if c["code"] == code)


def test_net_sales_includes_negative_returns(loaded):
    s = loaded.get("/api/dashboard/summary").json()
    main = comp(s, "SPT_MAIN")
    assert main["net_sales"] == 1000 + 3000 + 500 - 200 + 4000
    assert main["return_value"] == -200
    assert main["units_sold"] == 4  # return quantity is not a sale
    assert main["invoice_count"] == 4  # credit notes are not counted as invoices


def test_margin_uses_only_lines_with_cost_and_is_weighted(loaded):
    main = comp(loaded.get("/api/dashboard/summary").json(), "SPT_MAIN")
    # lines with cost: 1000/200, 3000/1000, -200/-50, 4000/100 -> profit 1250 on 7800 of corresponding sales
    assert main["gross_profit"] == 1250
    assert main["gross_margin_pct"] == round(1250 / 7800 * 100, 2)
    assert main["cost_coverage_pct"] == round(7800 / 8300 * 100, 1)


def test_cost_data_incomplete_withholds_profit_instead_of_misleading_numbers(loaded):
    nt = comp(loaded.get("/api/dashboard/summary").json(), "SPT_NT")
    assert nt["net_sales"] == 1000
    assert nt["gross_profit"] is None and nt["gross_margin_pct"] is None
    assert nt["cost_data_status"] == "incomplete"


def test_no_consolidated_total_and_companies_not_summed(loaded):
    s = loaded.get("/api/dashboard/summary").json()
    assert s["combined"] is None
    assert {c["code"] for c in s["companies"]} == {"SPT_MAIN", "SPT_NT"}
    codes = {w["code"] for w in s["warnings"]}
    assert {"COST_INCOMPLETE", "COMPANY_INCOMPLETE"} <= codes
    assert not {"INTERCOMPANY", "CUSTOMER_MISSING"} & codes


def test_consolidated_only_when_explicitly_enabled(loaded, settings):
    settings.allow_consolidated_totals = True
    try:
        s = loaded.get("/api/dashboard/summary").json()
        assert s["combined"]["net_sales"] == 8300 + 1000
    finally:
        settings.allow_consolidated_totals = False


def test_filters_company_date_salesperson_brand(loaded):
    g = lambda q: loaded.get("/api/dashboard/summary?" + q).json()
    assert comp(g("company=SPT_MAIN"), "SPT_MAIN")["net_sales"] == 8300 and len(g("company=SPT_MAIN")["companies"]) == 1
    assert comp(g("date_from=2026-08-04&date_to=2026-08-05&company=SPT_MAIN"), "SPT_MAIN")["net_sales"] == 3500
    assert comp(g("salesperson=ANAND&company=SPT_MAIN"), "SPT_MAIN")["net_sales"] == 3000
    assert comp(g("brand=DELL&company=SPT_MAIN"), "SPT_MAIN")["net_sales"] == 3000
    # customer / intercompany filters no longer exist: they are ignored and change nothing
    assert comp(g("customer=supertech&company=SPT_MAIN"), "SPT_MAIN")["net_sales"] == 8300
    assert comp(g("intercompany=only&company=SPT_MAIN"), "SPT_MAIN")["net_sales"] == 8300


def test_comparison_hidden_when_no_comparable_data(loaded):
    assert loaded.get("/api/dashboard/summary?date_from=2026-08-04&date_to=2026-08-10").json()["comparison"] is None


def test_comparison_shown_when_previous_period_exists(loaded):
    # period 08-08..08-10 -> previous period 08-05..08-07, fully covered by stored history (data starts 08-03)
    c = loaded.get("/api/dashboard/summary?date_from=2026-08-08&date_to=2026-08-10&company=SPT_MAIN").json()["comparison"]
    assert c and c["companies"][0]["net_sales_previous"] == 500 - 200
    assert c["companies"][0]["net_sales_change_pct"] == round((4000 - 300) / 300 * 100, 2)


def test_comparison_hidden_when_history_does_not_cover_previous_period(loaded):
    # period 08-04..08-10 -> previous 07-28..08-03, but history only starts 08-03: not comparable
    assert loaded.get("/api/dashboard/summary?date_from=2026-08-04&date_to=2026-08-10").json()["comparison"] is None


def test_trend_keeps_companies_separate(loaded):
    t = loaded.get("/api/dashboard/sales-trend?granularity=day").json()
    assert set(t["companies"]) == {"SPT_MAIN", "SPT_NT"}
    aug4 = next(s for s in t["series"] if s["period"] == "2026-08-04")
    assert aug4["by_company"] == {"SPT_MAIN": 3000, "SPT_NT": 700}
    wk = loaded.get("/api/dashboard/sales-trend?granularity=week").json()["series"]
    assert wk[0]["date_from"] == "2026-08-03" or wk[0]["date_from"] <= "2026-08-03"
    assert loaded.get("/api/dashboard/sales-trend?granularity=month").json()["series"][0]["label"] == "Aug 2026"


def test_salesperson_ranking_and_store_is_separate(loaded):
    items = loaded.get("/api/analytics/salespeople").json()["items"]
    top = items[0]
    assert top["label"] == "JAMAL" and top["net_sales"] == 1000 - 200 + 4000 + 700
    store = next(i for i in items if i["key"] == "STORE")
    assert store["is_store"] is True and store["label"] == "STORE"
    assert top["by_company"] == {"SPT_MAIN": 4800, "SPT_NT": 700}


def test_rashidtc_alias_display(loaded):
    labels = [i["label"] for i in loaded.get("/api/analytics/salespeople").json()["items"]]
    assert "RASHID TC" in labels


def test_analytics_pagination_search_and_unknown_dim(loaded):
    j = loaded.get("/api/analytics/salespeople?limit=1&offset=1").json()
    assert j["total"] == 4 and len(j["items"]) == 1
    assert loaded.get("/api/analytics/customers").status_code == 404
    assert loaded.get("/api/analytics/nonsense").status_code == 404
    assert loaded.get("/api/analytics/salespeople?limit=1000").status_code == 422


def test_transactions_pagination_sorting_search(loaded):
    j = loaded.get("/api/transactions?page_size=3&sort=taxable&dir=desc").json()
    assert j["total"] == 7 and len(j["items"]) == 3 and j["items"][0]["taxable_amount"] == 4000
    assert {t["code"]: t["net_sales"] for t in j["totals_by_company"]} == {"SPT_MAIN": 8300, "SPT_NT": 1000}
    assert loaded.get("/api/transactions?q=HOG-INV").json()["total"] == 2
    assert loaded.get("/api/transactions?line_type=return").json()["items"][0]["is_return"] is True
    assert loaded.get("/api/transactions?cost_status=missing&company=SPT_MAIN").json()["total"] == 1
    assert loaded.get("/api/transactions?sort=bogus").status_code == 422
    assert loaded.get("/api/transactions?page_size=500").status_code == 422


def test_search_treats_wildcards_literally(loaded):
    assert loaded.get("/api/transactions?q=%25").json()["total"] == 0
    assert loaded.get("/api/transactions?q=%27%3B%20DROP%20TABLE%20invoice_lines%3B--").json()["total"] == 0
    assert loaded.get("/api/transactions").json()["total"] == 7


def test_invoice_drilldown_has_lines_source_and_flags(loaded):
    d = loaded.get("/api/transactions/invoice", params={"company": "SPT_NT", "number": "HOG-INV-08-2026-1"}).json()
    assert "customer" not in d and "intercompany" not in d and len(d["lines"]) == 1
    ln = d["lines"][0]
    assert ln["source_sheet"] == "SPT NT" and ln["source_row"] == 2
    assert any(f["code"] == "ZERO_COST" for f in ln["flags"])
    assert d["totals"]["cost_data_status"] == "incomplete"
    assert loaded.get("/api/transactions/invoice", params={"company": "SPT_NT", "number": "NOPE"}).status_code == 404


def test_source_profit_fields_are_preserved_not_recomputed(loaded):
    d = loaded.get("/api/transactions/invoice", params={"company": "SPT_MAIN", "number": "HO-INV-08-2026-2"}).json()
    assert d["lines"][0]["company_profit_source"] == 1000 and d["lines"][0]["company_profit_pct_source"] == 0


def test_empty_database_gives_clear_empty_state(client, auth):
    s = client.get("/api/dashboard/summary").json()
    assert s["last_import"] is None and s["data_range"] is None
    assert any(w["code"] == "NO_DATA" for w in s["warnings"])
    assert client.get("/api/transactions").json()["total"] == 0
