"""Excel statistics result parser for stability data.

Parses Minitab-style Excel files containing shelf life predictions
and impurity time-series data from stability studies.

Usage:
    from webapp.backend.services.excel_parser import parse_stats_excel
    result = parse_stats_excel(excel_bytes)
    print(result.shelf_life)  # [ShelfLifeResult(...), ...]
"""

import io
import logging
import re
from dataclasses import dataclass, field
from typing import List, Optional

import openpyxl

logger = logging.getLogger(__name__)


@dataclass
class ShelfLifeResult:
    """Shelf life prediction for a single batch."""
    batch_id: str
    months: Optional[int]  # None if prediction is not available
    display: str  # Original text (e.g. "150", "예측불가")


@dataclass
class ImpurityTimepoint:
    """Impurity values at a specific timepoint."""
    month: int
    omeprazole_sulfone: Optional[float]
    individual_max: Optional[float]
    total_impurity: Optional[float]


@dataclass
class BatchImpurityData:
    """Impurity time-series data for a single batch."""
    batch_id: str
    condition: str  # e.g. "장기"
    timepoints: List[ImpurityTimepoint] = field(default_factory=list)


@dataclass
class ExcelStatsResult:
    """Aggregated statistics result from an Excel file."""
    shelf_life: List[ShelfLifeResult] = field(default_factory=list)
    impurity_data: List[BatchImpurityData] = field(default_factory=list)
    min_shelf_life_months: Optional[int] = None


def parse_stats_excel(excel_bytes: bytes) -> ExcelStatsResult:
    """Parse an Excel statistics file into structured data.

    Expected layout (Minitab output on sheet "순도"):
      Row 6: batch IDs in columns C, D, E, ...
      Row 8: shelf life predictions (integer or "예측불가")
      Row 11+: header row (조건, 런순서, 월, 배치, columns...)
      Row 12+: data rows per batch block (6 rows each)

    Args:
        excel_bytes: Raw .xlsx file bytes.

    Returns:
        ExcelStatsResult with shelf life and impurity data.
    """
    wb = openpyxl.load_workbook(io.BytesIO(excel_bytes), data_only=True)
    ws = wb.active

    result = ExcelStatsResult()

    # --- Parse shelf life from row 8 ---
    batch_ids_row6 = []
    for col in range(3, ws.max_column + 1):  # Start from column C
        val = ws.cell(row=6, column=col).value
        if val is not None:
            batch_ids_row6.append(str(val).strip())

    for i, batch_id in enumerate(batch_ids_row6):
        col = i + 3  # Column C = 3
        raw = ws.cell(row=8, column=col).value
        if raw is None:
            continue

        raw_str = str(raw).strip()
        months = None
        try:
            months = int(float(raw_str))
        except (ValueError, TypeError):
            pass

        result.shelf_life.append(ShelfLifeResult(
            batch_id=batch_id,
            months=months,
            display=raw_str,
        ))

    # Compute minimum shelf life
    valid_months = [sl.months for sl in result.shelf_life if sl.months is not None]
    result.min_shelf_life_months = min(valid_months) if valid_months else None

    # --- Parse impurity data blocks ---
    # Scan for header rows (containing "조건" and "월")
    header_rows = []
    for row in range(1, ws.max_row + 1):
        cell_b = ws.cell(row=row, column=2).value
        cell_d = ws.cell(row=row, column=4).value
        if cell_b and cell_d:
            b_str = str(cell_b).strip()
            d_str = str(cell_d).strip()
            if b_str == "조건" and d_str == "월":
                header_rows.append(row)

    logger.info("Found %d data block headers at rows: %s", len(header_rows), header_rows)

    for header_row in header_rows:
        batch_data = _parse_data_block(ws, header_row)
        if batch_data:
            result.impurity_data.append(batch_data)

    logger.info(
        "Excel parse complete: %d shelf life entries, %d impurity blocks, min=%s months",
        len(result.shelf_life), len(result.impurity_data), result.min_shelf_life_months,
    )

    wb.close()
    return result


def _parse_data_block(ws, header_row: int) -> Optional[BatchImpurityData]:
    """Parse a single impurity data block starting from a header row."""
    # Data starts on the row after the header
    data_start = header_row + 1

    # Read batch ID and condition from first data row
    condition = ws.cell(row=data_start, column=2).value
    batch_id = ws.cell(row=data_start, column=5).value

    if not batch_id:
        return None

    condition_str = str(condition).strip() if condition else "장기"
    batch_id_str = str(batch_id).strip()

    batch_data = BatchImpurityData(
        batch_id=batch_id_str,
        condition=condition_str,
    )

    # Read data rows until we hit an empty row or different block
    for row in range(data_start, ws.max_row + 1):
        month_val = ws.cell(row=row, column=4).value
        if month_val is None:
            break

        try:
            month = int(float(str(month_val)))
        except (ValueError, TypeError):
            break

        tp = ImpurityTimepoint(
            month=month,
            omeprazole_sulfone=_parse_float(ws.cell(row=row, column=6).value),
            individual_max=_parse_float(ws.cell(row=row, column=7).value),
            total_impurity=_parse_float(ws.cell(row=row, column=8).value),
        )
        batch_data.timepoints.append(tp)

    return batch_data if batch_data.timepoints else None


def _parse_float(val) -> Optional[float]:
    """Safely parse a cell value to float."""
    if val is None:
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None
