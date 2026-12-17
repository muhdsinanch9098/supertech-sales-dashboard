"""Ingestion boundary.

Anything that can produce an `Analysis` (parsed + validated rows and issues) can feed the same
validation review, overlap handling, persistence and analytics. Today there is one source, the Excel workbook.
A future ERP adapter implements `SalesSource` (fetch invoices from the ERP, map them to `ParsedRow`, add `Issue`s)
and the rest of the system does not change. No ERP connectivity is implemented.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.config import Settings
from app.importing.parser import Analysis, analyze_workbook


class SalesSource(Protocol):
    def analyze(self) -> Analysis:
        """Return validated source rows and findings for import review, without persisting transactions."""
        ...


class ExcelSource:
    def __init__(self, path: Path, settings: Settings) -> None:
        """Bind the workbook path and validation settings without reading the file."""
        self.path, self.settings = path, settings

    def analyze(self) -> Analysis:
        """Read the workbook and return its parsed rows, validation findings and blocking errors."""
        return analyze_workbook(self.path, self.settings)
