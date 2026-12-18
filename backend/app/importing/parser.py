"""Excel workbook parsing + validation. Pure (no database); returns an `Analysis`.

Imported as transactions: sheets named in TRANSACTION_SHEETS only.
'Overview' and 'Report View' are summaries: never imported as transactions, only used to reconcile totals.
"""
from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl

from app.config import Settings
from app.domain.finance import cost_status_for, to_decimal
from app.domain.normalize import (
    collapse,
    is_intercompany,
    is_return_move,
    norm_customer,
    NO_CUSTOMER,
    norm_salesperson,
    split_move,
)

TRANSACTION_SHEETS = {"SPT Main": "SPT_MAIN", "SPT NT": "SPT_NT"}
SUMMARY_SHEETS = {"Overview", "Report View"}
GLOBAL_CODE = "SPT_GLOBAL"
COLUMNS = [
    "Date", "Customer", "Product", "Category", "Brand", "Department", "Sales Person", "Move", "SO Reference",
    "Qty", "Product Cost", "Sold Cost", "Total Sold Cost", "Taxable Amount", "Cost", "Company Profit",
    "Company Profit Percentage",
]
REQUIRED = ["Date", "Customer", "Product", "Sales Person", "Qty", "Taxable Amount"]
TEXT_OPTIONAL = ["Category", "Brand", "Department", "Move", "SO Reference"]
NUM_OPTIONAL = ["Product Cost", "Sold Cost", "Total Sold Cost", "Cost", "Company Profit"]
TOLERANCE = Decimal("0.5")
MAX_LEN = {"Customer": 300, "Product": 2000, "Sales Person": 100, "Category": 200, "Brand": 100, "Department": 200, "Move": 200}


@dataclass
class Issue:
    severity: str  # error | warning | info
    code: str
    message: str
    sheet: str | None = None
    row: int | None = None
    field: str | None = None
    value: str | None = None


@dataclass
class ParsedRow:
    sheet: str
    row: int
    company_code: str
    invoice_date: date
    customer: str
    product: str
    category: str | None
    brand: str | None
    department: str | None
    salesperson_raw: str
    move: str | None
    so_reference: str | None
    qty: Decimal
    product_cost: Decimal
    sold_cost: Decimal
    total_sold_cost: Decimal
    taxable: Decimal
    cost: Decimal
    profit_source: Decimal
    pct_source: Decimal | None
    line_type: str = "sale"
    cost_status: str = "missing"
    line_key: str = ""

    @property
    def salesperson(self) -> str:
        """Return the salesperson lookup key while preserving the original spelling on the row."""
        return norm_salesperson(self.salesperson_raw)

    @property
    def invoice_number(self) -> str | None:
        """Return the invoice identifier without its parenthetical note, or None for a blank move."""
        return split_move(self.move)[0]


@dataclass
class SheetResult:
    name: str
    role: str  # transactions | summary | ignored
    company_code: str | None = None
    columns: list[str] = field(default_factory=list)
    missing_columns: list[str] = field(default_factory=list)
    raw_rows: int = 0
    rows: list[ParsedRow] = field(default_factory=list)
    rejected: int = 0
    date_min: date | None = None
    date_max: date | None = None
    taxable_total: Decimal | None = None
    samples: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Analysis:
    sheets: list[SheetResult]
    issues: list[Issue]
    blocking_errors: list[str]

    @property
    def all_rows(self) -> list[ParsedRow]:
        """Collect accepted rows in their original sheet and row order."""
        return [r for s in self.sheets for r in s.rows]

    @property
    def date_min(self) -> date | None:
        """Return the earliest reported sheet date, or None if no sheet has dates."""
        ds = [s.date_min for s in self.sheets if s.date_min]
        return min(ds) if ds else None

    @property
    def date_max(self) -> date | None:
        """Return the latest reported sheet date, or None if no sheet has dates."""
        ds = [s.date_max for s in self.sheets if s.date_max]
        return max(ds) if ds else None


def sha256_file(path: Path) -> str:
    """Stream the file and return its hexadecimal SHA-256 digest."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _clean_text(v: Any) -> str | None:
    """Collapse cell whitespace and represent missing or blank text as None."""
    if v is None:
        return None
    text = collapse(v)
    return text or None


def _to_date(v: Any) -> date | None:
    """Read date objects, ISO dates or day-first slash/dash dates; return None for unsupported values."""
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(v.strip(), fmt).date()
            except ValueError:
                continue
    return None


def _num(v: Any) -> tuple[Decimal | None, bool]:
    """Returns (value, ok). Blank -> (None, True); unparseable -> (None, False)."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None, True
    d = to_decimal(v)
    return (d, True) if d is not None else (None, False)


def _q(d: Decimal, places: str = "0.0001") -> Decimal:
    """Round a parsed decimal to the given precision, defaulting to four fractional digits."""
    return d.quantize(Decimal(places))


def _read_sheet(ws) -> tuple[list[str], list[tuple[int, list[Any]]]]:
    """Return cleaned headers and nonblank data rows paired with their one-based worksheet row numbers."""
    rows_iter = ws.iter_rows(values_only=True)
    header_raw = next(rows_iter, None)
    if header_raw is None:
        return [], []
    header = [collapse(h) if h is not None else "" for h in header_raw]
    data = []
    for idx, row in enumerate(rows_iter, start=2):
        if row is None or all(c is None or (isinstance(c, str) and not c.strip()) for c in row):
            continue
        data.append((idx, list(row)))
    return header, data


def _base_key(r: ParsedRow) -> str:
    """Serialize line identity fields before the within-sheet occurrence number is added."""
    parts = [
        r.company_code, r.invoice_date.isoformat(), norm_customer(r.customer), r.product, r.move or "",
        r.so_reference or "", r.salesperson, str(r.qty), str(r.taxable), str(r.cost), str(r.total_sold_cost),
    ]
    return "|".join(parts)


def _parse_transaction_sheet(ws, name: str, code: str, settings: Settings, issues: list[Issue]) -> SheetResult:
    """Validate a company sheet, append findings and return accepted rows and preview statistics."""
    res = SheetResult(name=name, role="transactions", company_code=code)
    header, data = _read_sheet(ws)
    res.columns = [h for h in header if h]
    res.raw_rows = len(data)
    canonical = {c.casefold(): c for c in COLUMNS}
    col_idx: dict[str, int] = {}
    for i, h in enumerate(header):
        c = canonical.get(h.casefold())
        if c and c not in col_idx:
            col_idx[c] = i
    res.missing_columns = [c for c in COLUMNS if c not in col_idx]
    # A sheet without any Customer column (for example when customer names are withheld on purpose) is accepted:
    # its lines are stored under one placeholder name and excluded from customer rankings and counts.
    no_customer_column = "Customer" not in col_idx
    missing_required = [c for c in REQUIRED if c not in col_idx and c != "Customer"]
    if no_customer_column:
        issues.append(Issue("warning", "CUSTOMER_COLUMN_MISSING", f"Sheet '{name}' has no Customer column. Its lines are imported without customer names; customer analysis and intercompany checks are not possible for this sheet.", name, None, "Customer"))
    for c in res.missing_columns:
        if c in missing_required or c == "Customer":
            continue
        issues.append(Issue("warning", "MISSING_COLUMN", f"Optional column '{c}' is missing in sheet '{name}'; values treated as blank.", name, None, c))
    if missing_required:
        issues.append(Issue("error", "MISSING_REQUIRED_COLUMN", f"Sheet '{name}' is missing required column(s): {', '.join(missing_required)}.", name))
        return res

    def cell(row: list[Any], col: str) -> Any:
        """Read a canonical column by name; absent columns and short rows yield None."""
        i = col_idx.get(col)
        return row[i] if i is not None and i < len(row) else None

    seen: Counter[str] = Counter()
    first_row_of: dict[str, int] = {}
    today = date.today()
    for src_row, row in data:
        errs: list[Issue] = []
        d = _to_date(cell(row, "Date"))
        if d is None:
            errs.append(Issue("error", "INVALID_DATE" if cell(row, "Date") is not None else "MISSING_REQUIRED", "Date is missing or not a valid date.", name, src_row, "Date", str(cell(row, "Date"))))
        texts = {c: _clean_text(cell(row, c)) for c in ["Customer", "Product", "Sales Person", *TEXT_OPTIONAL]}
        if no_customer_column:
            texts["Customer"] = NO_CUSTOMER
        for c in ("Customer", "Product", "Sales Person"):
            if not texts[c]:
                errs.append(Issue("error", "MISSING_REQUIRED", f"{c} is empty.", name, src_row, c))
        for c, limit in MAX_LEN.items():
            if texts.get(c) and len(texts[c]) > limit:
                errs.append(Issue("error", "FIELD_TOO_LONG", f"{c} is longer than {limit} characters.", name, src_row, c, texts[c][:80]))
        nums: dict[str, Decimal | None] = {}
        for c in ["Qty", "Taxable Amount", *NUM_OPTIONAL, "Company Profit Percentage"]:
            val, ok = _num(cell(row, c))
            if not ok:
                errs.append(Issue("error", "INVALID_NUMBER", f"{c} is not a number.", name, src_row, c, str(cell(row, c))[:100]))
            nums[c] = val
        for c in ("Qty", "Taxable Amount"):
            if nums[c] is None and not any(e.field == c for e in errs):
                errs.append(Issue("error", "MISSING_REQUIRED", f"{c} is empty.", name, src_row, c))
        if errs:
            issues.extend(errs)
            res.rejected += 1
            continue
        assert d and nums["Qty"] is not None and nums["Taxable Amount"] is not None
        z = Decimal(0)
        pr = ParsedRow(
            sheet=name, row=src_row, company_code=code, invoice_date=d,
            customer=texts["Customer"] or "", product=texts["Product"] or "",
            category=texts["Category"], brand=texts["Brand"], department=texts["Department"],
            salesperson_raw=texts["Sales Person"] or "", move=texts["Move"], so_reference=texts["SO Reference"],
            qty=_q(nums["Qty"], "0.001"), product_cost=_q(nums["Product Cost"] or z), sold_cost=_q(nums["Sold Cost"] or z),
            total_sold_cost=_q(nums["Total Sold Cost"] or z), taxable=_q(nums["Taxable Amount"]), cost=_q(nums["Cost"] or z),
            profit_source=_q(nums["Company Profit"] or z),
            pct_source=None if nums["Company Profit Percentage"] is None else _q(nums["Company Profit Percentage"], "0.0001"),
        )
        # Classification
        if pr.product.upper() == "EXPENSE":
            pr.line_type = "expense"
        elif is_return_move(pr.move) or pr.qty < 0 or pr.taxable < 0:
            pr.line_type = "return"
        else:
            pr.line_type = "sale"
        pr.cost_status = cost_status_for(pr.cost)
        base = _base_key(pr)
        occ = seen[base]
        seen[base] += 1
        pr.line_key = hashlib.sha256(f"{base}#{occ}".encode()).hexdigest()
        if occ > 0:
            first = first_row_of[base]
            issues.append(Issue("warning", "DUPLICATE_IN_FILE", f"Identical to row {first} (same invoice, product, quantity and amount). Kept as a separate line; please confirm it is not a double entry.", name, src_row, "Move", pr.move))
        else:
            first_row_of[base] = src_row
        _row_checks(pr, issues, today)
        res.rows.append(pr)

    _sheet_aggregates(res, issues, settings)
    return res


def _row_checks(r: ParsedRow, issues: list[Issue], today: date) -> None:
    """Append nonblocking date, return-sign and cost warnings for an accepted row."""
    n = r.sheet
    if r.invoice_date > today:
        issues.append(Issue("warning", "FUTURE_DATE", "Invoice date is in the future.", n, r.row, "Date", r.invoice_date.isoformat()))
    if r.line_type == "expense":
        return
    has_rinv = is_return_move(r.move)
    if has_rinv and (r.qty > 0 or r.taxable > 0):
        issues.append(Issue("warning", "RETURN_SIGN_MISMATCH", "Return invoice (RINV) with a positive quantity or amount.", n, r.row, "Taxable Amount", str(r.taxable)))
    elif not has_rinv and (r.qty < 0 or r.taxable < 0):
        issues.append(Issue("warning", "RETURN_NOT_FLAGGED", "Negative quantity/amount on an invoice number that is not a return (RINV).", n, r.row, "Move", r.move))
    if r.taxable != 0 and r.cost == 0:
        issues.append(Issue("warning", "ZERO_COST", "Cost is zero or blank for a line with sales; profit is not calculated for it.", n, r.row, "Cost", "0"))
    elif r.line_type == "sale" and r.cost > 0 and r.taxable < r.cost:
        issues.append(Issue("warning", "BELOW_COST", "Taxable amount is below cost (negative profit). Please check.", n, r.row, "Taxable Amount", str(r.taxable)))


def _sheet_aggregates(res: SheetResult, issues: list[Issue], settings: Settings) -> None:
    """Fill preview dates, totals and samples from accepted rows and append sheet-level findings."""
    name = res.name
    rows = res.rows
    if not rows:
        return
    res.date_min = min(r.invoice_date for r in rows)
    res.date_max = max(r.invoice_date for r in rows)
    res.taxable_total = sum((r.taxable for r in rows if r.line_type != "expense"), Decimal(0))
    for r in rows[:5]:
        res.samples.append({"row": r.row, "values": {
            "Date": r.invoice_date.isoformat(), "Customer": r.customer, "Product": r.product, "Sales Person": r.salesperson_raw,
            "Move": r.move, "Qty": float(r.qty), "Taxable Amount": float(r.taxable), "Cost": float(r.cost)}})
    returns = [r for r in rows if r.line_type == "return"]
    if returns:
        total = sum((r.taxable for r in returns), Decimal(0))
        issues.append(Issue("info", "NEGATIVE_RETURN", f"{len(returns)} return line(s) totalling {total:,.2f}. Returns are kept as negative amounts inside net sales (accounting treatment pending confirmation).", name, returns[0].row))
    expenses = [r for r in rows if r.line_type == "expense"]
    if expenses:
        issues.append(Issue("info", "EXPENSE_LINE", f"{len(expenses)} line(s) with product 'EXPENSE' (no category/brand, amount {sum((r.taxable for r in expenses), Decimal(0)):,.2f}). Stored but excluded from sales, invoice and customer counts.", name, expenses[0].row))
    inter: dict[str, list[ParsedRow]] = defaultdict(list)
    for r in rows:
        if r.line_type != "expense" and is_intercompany(r.customer, settings.intercompany_patterns):
            inter[r.customer].append(r)
    for cust, lst in inter.items():
        total = sum((r.taxable for r in lst), Decimal(0))
        issues.append(Issue("warning", "POSSIBLE_INTERCOMPANY", f"{len(lst)} line(s) totalling {total:,.2f} sold to '{cust}', which looks like an intercompany customer. Not eliminated; totals are not consolidated.", name, lst[0].row, "Customer", cust))
    no_so = [r for r in rows if r.line_type != "expense" and not r.so_reference]
    if no_so:
        issues.append(Issue("info", "MISSING_SO_REFERENCE", f"{len(no_so)} line(s) have no SO Reference.", name, no_so[0].row, "SO Reference"))
    variants: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        variants[r.salesperson].add(r.salesperson_raw)
    for key, raws in variants.items():
        if len(raws) > 1:
            issues.append(Issue("info", "SALESPERSON_SPELLING", f"Sales person spellings merged into '{key}': {', '.join(sorted(raws))}.", name, None, "Sales Person"))


def _parse_report_view(ws) -> dict[str, Any] | None:
    """Reads the 'Report View' summary: {'rows': {NAME: {'SPT MAIN':..}}, 'stated_total': {...}}."""
    grid = [list(r) for r in ws.iter_rows(values_only=True)]
    hdr_i = hdr_j = None
    for i, row in enumerate(grid):
        for j, v in enumerate(row):
            if isinstance(v, str) and v.strip().upper() == "NAME":
                hdr_i, hdr_j = i, j
                break
        if hdr_i is not None:
            break
    if hdr_i is None:
        return None
    cols = {}
    for j in range(hdr_j + 1, len(grid[hdr_i])):
        v = grid[hdr_i][j]
        if isinstance(v, str) and v.strip():
            cols[v.strip().upper()] = j
    rows: dict[str, dict[str, Decimal]] = {}
    stated: dict[str, Decimal] | None = None
    for row in grid[hdr_i + 1:]:
        name = row[hdr_j] if hdr_j < len(row) else None
        if not isinstance(name, str) or not name.strip():
            continue
        vals = {c: (to_decimal(row[j]) or Decimal(0)) if j < len(row) else Decimal(0) for c, j in cols.items()}
        if name.strip().upper() == "TOTAL":
            stated = vals
        else:
            rows[collapse(name).upper()] = vals
    return {"rows": rows, "stated_total": stated}


def _reconcile(report: dict[str, Any], sheets: list[SheetResult], issues: list[Issue]) -> None:
    """Append discrepancies and unmatched-group notices without altering summary or transaction values."""
    sheet_by_code = {s.company_code: s for s in sheets if s.role == "transactions" and s.rows}
    col_for = {"SPT_MAIN": "SPT MAIN", "SPT_NT": "SPT NT"}
    rows = report["rows"]
    for code, col in col_for.items():
        s = sheet_by_code.get(code)
        if not s:
            continue
        summary_sum = sum((v.get(col, Decimal(0)) for v in rows.values()), Decimal(0))
        if abs(summary_sum - (s.taxable_total or 0)) > TOLERANCE:
            issues.append(Issue("warning", "RECONCILIATION_COLUMN", f"'Report View' {col} column sums to {summary_sum:,.2f} but sheet '{s.name}' totals {s.taxable_total:,.2f}.", "Report View"))
        # per person (names present in both)
        per_person: dict[str, Decimal] = defaultdict(lambda: Decimal(0))
        for r in s.rows:
            if r.line_type != "expense":
                per_person[r.salesperson.replace(" ", "")] += r.taxable
        for name, vals in rows.items():
            key = name.replace(" ", "")
            if key in per_person and abs(vals.get(col, Decimal(0)) - per_person[key]) > TOLERANCE:
                issues.append(Issue("warning", "RECONCILIATION_PERSON", f"'Report View' shows {name} {col} = {vals.get(col, 0):,.2f}; transaction lines total {per_person[key]:,.2f}.", "Report View", None, name))
    stated = report.get("stated_total")
    if stated and "TOTAL" in stated:
        row_total_sum = sum((v.get("TOTAL", Decimal(0)) for v in rows.values()), Decimal(0))
        if abs(row_total_sum - stated["TOTAL"]) > TOLERANCE:
            issues.append(Issue("warning", "RECONCILIATION_STATED_TOTAL", f"'Report View' stated TOTAL is {stated['TOTAL']:,.2f} but its own rows add up to {row_total_sum:,.2f} (difference {row_total_sum - stated['TOTAL']:,.2f}). A row may be missing from the stated total formula.", "Report View"))
    salesperson_keys = {r.salesperson.replace(" ", "") for s in sheets for r in s.rows}
    group_rows = [n for n in rows if n.replace(" ", "") not in salesperson_keys]
    for n in group_rows:
        issues.append(Issue("info", "SUMMARY_GROUP_ROW", f"'Report View' row '{n}' is a group that does not match a single sales person; it is not compared individually.", "Report View", None, n))
    global_total = sum((v.get("SPT GLOBAL", Decimal(0)) for v in rows.values()), Decimal(0))
    if global_total != 0:
        issues.append(Issue("warning", "GLOBAL_INCOMPLETE", f"'Report View' shows SPT Global sales of {global_total:,.2f} but no transaction-level sheet exists. SPT Global stays 'incomplete' and is not imported.", "Report View"))


def analyze_workbook(path: Path, settings: Settings) -> Analysis:
    """Parse recognized sheets and return accepted rows, validation findings and import blockers."""
    issues: list[Issue] = []
    blocking: list[str] = []
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # corrupt / not a real xlsx
        return Analysis([], [Issue("error", "UNREADABLE_FILE", f"The file could not be read as an .xlsx workbook ({type(exc).__name__}).")], ["The file could not be read as an .xlsx workbook."])
    sheets: list[SheetResult] = []
    report: dict[str, Any] | None = None
    try:
        for ws in wb.worksheets:
            name = ws.title.strip()
            if name in TRANSACTION_SHEETS:
                sheets.append(_parse_transaction_sheet(ws, name, TRANSACTION_SHEETS[name], settings, issues))
            elif name in SUMMARY_SHEETS:
                sheets.append(SheetResult(name=name, role="summary"))
                if name == "Report View":
                    report = _parse_report_view(ws)
            else:
                sheets.append(SheetResult(name=name, role="ignored"))
                issues.append(Issue("info", "UNKNOWN_SHEET", f"Sheet '{name}' is not recognised and was ignored.", name))
    finally:
        wb.close()
    found = {s.name for s in sheets if s.role == "transactions"}
    for sheet_name in TRANSACTION_SHEETS:
        if sheet_name not in found:
            issues.append(Issue("warning" if found else "error", "MISSING_SHEET", f"Transaction sheet '{sheet_name}' was not found in the workbook.", sheet_name))
    if not found:
        blocking.append("No transaction sheets ('SPT Main' / 'SPT NT') were found.")
    for s in sheets:
        if s.role == "transactions" and any(c in REQUIRED and c != "Customer" for c in s.missing_columns):
            blocking.append(f"Sheet '{s.name}' is missing required columns.")
    if found and not any(s.rows for s in sheets):
        blocking.append("No valid transaction rows were found.")
    if report:
        _reconcile(report, sheets, issues)
    else:
        if any(s.name == "Report View" for s in sheets):
            issues.append(Issue("info", "SUMMARY_UNREADABLE", "'Report View' could not be read, so totals were not reconciled.", "Report View"))
    issues.append(Issue("info", "SUMMARY_NOT_IMPORTED", "'Overview' and 'Report View' are summaries and are never imported as transactions.", None))
    return Analysis(sheets, issues, blocking)
