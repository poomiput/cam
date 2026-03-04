"""
Export utilities: generate XLSX from attendance logs.
"""

import io
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side


def generate_xlsx(logs: list[dict]) -> io.BytesIO:
    """
    Generate a formatted XLSX file from attendance log dicts.
    Returns a BytesIO buffer ready for streaming.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance Logs"

    # ---- Header styling ----
    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_alignment = Alignment(horizontal="center", vertical="center")
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    headers = ["#", "Student ID", "Name", "Timestamp", "Camera", "Confidence (%)", "Distance", "Status"]
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = thin_border

    # ---- Data rows ----
    status_fills = {
        "confirmed": PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid"),
        "uncertain": PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid"),
        "unknown": PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid"),
        "rejected": PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid"),
    }

    for idx, log in enumerate(logs, 1):
        row = idx + 1
        ws.cell(row=row, column=1, value=idx).border = thin_border
        ws.cell(row=row, column=2, value=log.get("student_id", "")).border = thin_border
        ws.cell(row=row, column=3, value=log.get("name", "")).border = thin_border
        ws.cell(row=row, column=4, value=log.get("timestamp", "")).border = thin_border
        ws.cell(row=row, column=5, value=log.get("camera_id", "")).border = thin_border
        ws.cell(row=row, column=6, value=round(log.get("confidence", 0), 1)).border = thin_border
        ws.cell(row=row, column=7, value=round(log.get("distance", 1.0), 4)).border = thin_border

        status_cell = ws.cell(row=row, column=8, value=log.get("status", ""))
        status_cell.border = thin_border
        fill = status_fills.get(log.get("status", ""), None)
        if fill:
            status_cell.fill = fill

    # ---- Column widths ----
    widths = [5, 15, 20, 22, 10, 15, 12, 12]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + i)].width = w

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer
