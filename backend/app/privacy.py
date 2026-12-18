"""Customer details are never shown or exported. Customer data may still sit in the database (older imports), so every
public response filters it out here instead of relying on what was stored."""
from __future__ import annotations

from typing import Any

from sqlalchemy import or_

from app.models import ImportValidationIssue

HIDDEN_ISSUE_CODES = ("CUSTOMER_COLUMN_MISSING", "POSSIBLE_INTERCOMPANY")


def visible_issue_clause():
    """SQL condition that keeps a validation issue only if it says nothing about customers."""
    I = ImportValidationIssue
    return (
        or_(I.field.is_(None), I.field != "Customer"),
        I.code.not_in(HIDDEN_ISSUE_CODES),
    )


def public_sheets(sheets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return stored sheet summaries without the Customer column or customer sample values."""
    out = []
    for s in sheets or []:
        s = dict(s)
        s["columns"] = [c for c in s.get("columns", []) if c != "Customer"]
        s["missing_columns"] = [c for c in s.get("missing_columns", []) if c != "Customer"]
        s["sample_rows"] = [{"row": r["row"], "values": {k: v for k, v in r["values"].items() if k != "Customer"}} for r in s.get("sample_rows", [])]
        out.append(s)
    return out
