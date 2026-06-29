"""Export service — Excel and CSV generation for scores and reports."""

import io
import csv
import logging
from datetime import datetime, timezone
from typing import List

logger = logging.getLogger(__name__)


def export_to_excel(data: List[dict], filename: str) -> bytes:
    """Generate a styled Excel (.xlsx) file from a list of dicts using openpyxl.

    Parameters
    ----------
    data : list[dict]
        Each dict represents a row. Keys become column headers.
    filename : str
        Base filename (used for worksheet title only).

    Returns
    -------
    bytes
        The Excel file as raw bytes.
    """
    if not data:
        # Return empty workbook with just headers
        return _empty_excel("No data available")

    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    except ImportError:
        logger.warning("openpyxl not installed — falling back to CSV")
        return export_to_csv(data)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = filename[:31]  # Sheet title max 31 chars

    # Headers from first row keys
    headers = list(data[0].keys())

    # Header styling
    header_font = Font(name="Microsoft YaHei", bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid")
    header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )
    cell_alignment = Alignment(vertical="center")

    # Write headers
    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = thin_border

    # Write data rows
    for row_idx, row_data in enumerate(data, 2):
        for col_idx, header in enumerate(headers, 1):
            value = row_data.get(header, "")
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.alignment = cell_alignment
            cell.border = thin_border

            # Alternate row color
            if row_idx % 2 == 0:
                cell.fill = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")

    # Auto-fit column widths
    for col_idx in range(1, len(headers) + 1):
        max_length = 0
        for row_idx in range(1, len(data) + 2):
            cell_value = ws.cell(row=row_idx, column=col_idx).value
            if cell_value:
                # Estimate width: CJK chars ~2, ASCII ~1
                width = sum(2 if ord(str(c)) > 127 else 1 for c in str(cell_value))
                max_length = max(max_length, width)
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = min(max_length + 4, 50)

    # Freeze header row
    ws.freeze_panes = "A2"

    # Auto-filter
    ws.auto_filter.ref = f"A1:{openpyxl.utils.get_column_letter(len(headers))}{len(data) + 1}"

    # Save to bytes
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output.getvalue()


def _empty_excel(message: str) -> bytes:
    """Generate an Excel file with just a message."""
    try:
        import openpyxl
    except ImportError:
        return export_to_csv([{"message": message}])

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.cell(row=1, column=1, value=message)
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output.getvalue()


def export_to_csv(data: List[dict]) -> bytes:
    """Generate a CSV file from a list of dicts.

    Parameters
    ----------
    data : list[dict]
        Each dict represents a row. Keys become column headers.

    Returns
    -------
    bytes
        UTF-8 CSV with BOM for Excel compatibility.
    """
    output = io.StringIO()

    if data:
        headers = list(data[0].keys())
        writer = csv.DictWriter(output, fieldnames=headers, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(data)
    else:
        output.write("No data available\n")

    # Add BOM for Excel UTF-8 detection
    return ("﻿" + output.getvalue()).encode("utf-8")


def generate_score_report_template() -> bytes:
    """Generate a blank score import template as Excel.

    Returns an .xlsx file with column headers and validation hints,
    ready for teachers to fill in and batch-import.
    """
    headers = [
        "StudentID",
        "SubjectID",
        "ExamType",
        "ScoreValue",
        "TotalScore",
        "ExamDate",
        "Term",
        "GradeRank",
        "Notes",
    ]

    example_row = [
        "2024001",
        "1",
        "midterm",
        "85.5",
        "100",
        "2025-01-15",
        "2024-2025-1",
        "15",
        "",
    ]

    data = [{h: v for h, v in zip(headers, example_row)}]

    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.worksheet.datavalidation import DataValidation

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Score Import Template"

        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")

        for col_idx, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center")

        # Write example row
        for col_idx, value in enumerate(example_row, 1):
            ws.cell(row=2, column=col_idx, value=value)

        # Add data validation for ExamType
        exam_type_val = DataValidation(
            type="list",
            formula1='"midterm,final,quiz,monthly,homework"',
            allow_blank=True,
        )
        exam_type_val.prompt = "Select exam type"
        ws.add_data_validation(exam_type_val)
        exam_type_val.add("C2:C1000")

        # Set column widths
        widths = [15, 12, 12, 12, 12, 14, 14, 12, 30]
        for col_idx, w in enumerate(widths, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = w

        ws.freeze_panes = "A2"

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        return output.getvalue()

    except ImportError:
        # Fallback to CSV
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=headers)
        writer.writeheader()
        writer.writerow({h: v for h, v in zip(headers, example_row)})
        return ("﻿" + output.getvalue()).encode("utf-8")
