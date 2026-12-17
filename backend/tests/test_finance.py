from decimal import Decimal as D

from app.domain import finance
from app.domain.normalize import is_intercompany, split_move, norm_salesperson


def test_margin_is_weighted_not_average_of_rows():
    # row 1: 100 sales / 10 profit (10%), row 2: 900 sales / 90 profit (10%) -> still 10%
    profit, sales = D(10) + D(90), D(100) + D(900)
    assert finance.margin_pct(profit, sales) == D(10)
    # row 1 is 50%, row 2 is 10%: the average of percentages would be 30%; the correct weighted figure is 14%
    assert finance.margin_pct(D(50) + D(90), D(100) + D(900)) == D(14)


def test_zero_denominator_returns_none():
    assert finance.margin_pct(D(5), D(0)) is None
    assert finance.margin_pct(None, D(10)) is None
    assert finance.coverage_pct(D(0), D(0)) is None


def test_cost_status_threshold():
    assert finance.cost_data_status(D(95), D(100), 0.9) == "ok"
    assert finance.cost_data_status(D(50), D(100), 0.9) == "incomplete"
    assert finance.cost_data_status(D(0), D(100), 0.9) == "incomplete"
    assert finance.cost_data_status(None, D(100), 0.9) == "incomplete"


def test_cost_status_for_line():
    assert finance.cost_status_for(D(0)) == "missing"
    assert finance.cost_status_for(D("12.5")) == "present"
    assert finance.cost_status_for(D("-5")) == "present"  # return lines carry negative cost


def test_pct_change_handles_zero_previous():
    assert finance.pct_change(D(110), D(100)) == 10.0
    assert finance.pct_change(D(10), D(0)) is None


def test_split_move_and_names():
    assert split_move("HO-INV-08-2026-8931 (CPOI:17411)") == ("HO-INV-08-2026-8931", "CPOI:17411")
    assert split_move("HOJ-RINV-08-2026-0021") == ("HOJ-RINV-08-2026-0021", None)
    assert split_move(None) == (None, None)
    assert norm_salesperson("  Rashid   tc ") == "RASHID TC"


def test_intercompany_detection():
    assert is_intercompany("Supertech Global Jafza", ["SUPERTECH"])
    assert not is_intercompany("Acme Trading", ["SUPERTECH"])
