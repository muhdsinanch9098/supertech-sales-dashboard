"""Pure normalisation helpers (no I/O)."""
from __future__ import annotations

import re

NO_CUSTOMER = "(Customer not provided)"  # stored when a sheet has no Customer column at all

_INVOICE_RE = re.compile(r"^\s*([A-Za-z]{2,5}-R?INV-\d{2}-\d{4}-\d+)\s*(?:\((.*)\))?\s*$", re.IGNORECASE)


def collapse(text: str) -> str:
    """Trim surrounding whitespace and join whitespace-separated words with single spaces."""
    return " ".join(str(text).split())


def norm_customer(name: str) -> str:
    """Return the uppercase, whitespace-normalized customer lookup key."""
    return collapse(name).upper()


def norm_salesperson(name: str) -> str:
    """Return the uppercase, whitespace-normalized salesperson lookup key."""
    return collapse(name).upper()


def norm_product(name: str) -> str:
    """Normalize whitespace in a product name without changing its case."""
    return collapse(name)


def display_salesperson(normalized: str, aliases: dict[str, str]) -> str:
    """Use the configured display alias, falling back to the normalized name."""
    return aliases.get(normalized, normalized)


def is_store(normalized: str) -> bool:
    """Check whether the normalized salesperson key denotes the store account."""
    return normalized == "STORE"


def is_intercompany(customer_name: str, patterns: list[str]) -> bool:
    """A *possible* intercompany customer: the name contains one of the configured patterns."""
    upper = customer_name.upper()
    return any(p.strip().upper() in upper for p in patterns if p.strip())


def split_move(move: str | None) -> tuple[str | None, str | None]:
    """'HO-INV-08-2026-8931 (CPOI:17411)' -> ('HO-INV-08-2026-8931', 'CPOI:17411')."""
    if not move or not str(move).strip():
        return None, None
    text = str(move).strip()
    m = _INVOICE_RE.match(text)
    if m:
        return m.group(1).upper(), (m.group(2) or "").strip() or None
    head, _, tail = text.partition("(")
    return head.strip() or text, (tail.rstrip(") ").strip() or None)


def is_return_move(move: str | None) -> bool:
    """Check for the RINV return marker anywhere in the move, ignoring case."""
    return bool(move) and "RINV" in str(move).upper()
