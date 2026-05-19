"""
openpyxl Excel exporter for IFRS statements and ESG report.

Each function returns a BytesIO ready to attach to an HttpResponse.
"""
from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .common import BRAND_PRIMARY, BRAND_GREY, fmt_period


# ---------- Styling helpers -------------------------------------------------

NAVY = BRAND_PRIMARY.replace("#", "")
GREY = BRAND_GREY.replace("#", "")
BORDER = Border(
    left=Side(style="thin", color="cbd5e1"),
    right=Side(style="thin", color="cbd5e1"),
    top=Side(style="thin", color="cbd5e1"),
    bottom=Side(style="thin", color="cbd5e1"),
)
HEADER_FILL = PatternFill("solid", fgColor=NAVY)
ALT_FILL = PatternFill("solid", fgColor=GREY)
HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
TITLE_FONT = Font(bold=True, size=16, color=NAVY)
SUB_FONT = Font(italic=True, size=10, color="555555")
TOTAL_FONT = Font(bold=True, size=11)


def _autosize(ws):
    for col in ws.columns:
        first_cell = col[0]
        if isinstance(first_cell.column, int):
            letter = get_column_letter(first_cell.column)
        else:
            letter = first_cell.column
        max_len = 12
        for cell in col:
            try:
                if cell.value is not None:
                    max_len = max(max_len, len(str(cell.value)))
            except Exception:
                continue
        ws.column_dimensions[letter].width = min(max_len + 2, 60)


def _write_header(ws, title: str, subtitle: str, ncols: int):
    ws["A1"] = "Sage Pro — IFRS Accounting & ESG"
    ws["A1"].font = SUB_FONT
    ws["A2"] = title
    ws["A2"].font = TITLE_FONT
    ws["A3"] = subtitle
    ws["A3"].font = SUB_FONT
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncols)
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=ncols)


def _write_table_header(ws, row: int, headers: list[str]):
    for col, h in enumerate(headers, start=1):
        c = ws.cell(row=row, column=col, value=h)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT
        c.alignment = Alignment(horizontal="left", vertical="center")
        c.border = BORDER


def _write_rows(ws, start_row: int, rows: list[list], number_cols: list[int] | None = None):
    number_cols = number_cols or []
    for ridx, row in enumerate(rows):
        actual_row = start_row + ridx
        fill = ALT_FILL if ridx % 2 == 1 else None
        for cidx, val in enumerate(row, start=1):
            cell = ws.cell(row=actual_row, column=cidx, value=val)
            cell.border = BORDER
            if fill:
                cell.fill = fill
            if cidx in number_cols and isinstance(val, (int, float)):
                cell.number_format = "#,##0.00"
                cell.alignment = Alignment(horizontal="right")


# ---------- IFRS statements -------------------------------------------------

def balance_sheet_xlsx(bs, currency: str = "USD") -> io.BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = "Balance Sheet"
    _write_header(ws, "Statement of Financial Position",
                  f"{bs.company_code} — {fmt_period(bs.as_at, bs.as_at)}", 2)
    _write_table_header(ws, 5, ["Line item", f"Amount ({currency})"])
    rows: list[list] = []
    def push_section(section_title, sections, total_label, total_value):
        rows.append([section_title, None])
        for sec in sections:
            rows.append([f"  {sec.title}", None])
            for it in sec.items:
                rows.append([f"    {it.name}", float(it.amount)])
            rows.append([f"  Subtotal — {sec.title}", float(sec.subtotal)])
        rows.append([total_label, float(total_value)])

    push_section("ASSETS",      bs.assets,      "Total assets",      bs.total_assets)
    push_section("LIABILITIES", bs.liabilities, "Total liabilities", bs.total_liabilities)
    push_section("EQUITY",      bs.equity,      "Total equity",      bs.total_equity)
    rows.append(["Total liabilities and equity",
                 float(bs.total_liabilities + bs.total_equity)])
    rows.append(["Check (assets - L+E)",
                 float(bs.total_assets - bs.total_liabilities - bs.total_equity)])
    _write_rows(ws, 6, rows, number_cols=[2])
    # Make total rows bold
    for r_idx in range(6, 6 + len(rows)):
        v = ws.cell(row=r_idx, column=1).value
        if v and (v.startswith("Total") or v.startswith("Check") or v.startswith("ASSETS") or v.startswith("LIABILITIES") or v.startswith("EQUITY")):
            for col in (1, 2):
                ws.cell(row=r_idx, column=col).font = TOTAL_FONT
    _autosize(ws)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def income_statement_xlsx(pl, currency: str = "USD") -> io.BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = "P&L"
    _write_header(ws, "Statement of Profit or Loss",
                  f"{pl.company_code} — {fmt_period(pl.period_start, pl.period_end)}", 2)
    _write_table_header(ws, 5, ["Line", f"Amount ({currency})"])
    rows = [
        ["Revenue", float(pl.total_revenue)],
        ["  Less: Cost of sales", float(-sum(i.amount for i in pl.cost_of_sales))],
        ["Gross profit", float(pl.gross_profit)],
        ["  Less: Operating expenses", float(-sum(i.amount for i in pl.operating_expenses))],
        ["  Add: Other income", float(sum(i.amount for i in pl.other_income))],
        ["Operating profit", float(pl.operating_profit)],
        ["  Less: Finance costs", float(-sum(i.amount for i in pl.finance_costs))],
        ["Profit before tax", float(pl.profit_before_tax)],
        ["  Less: Income tax expense", float(-sum(i.amount for i in pl.tax_expense))],
        ["Profit for the period", float(pl.profit_for_period)],
    ]
    _write_rows(ws, 6, rows, number_cols=[2])
    # Bold subtotals
    bold_rows = {"Gross profit", "Operating profit", "Profit before tax", "Profit for the period", "Revenue"}
    for r_idx in range(6, 6 + len(rows)):
        if ws.cell(row=r_idx, column=1).value in bold_rows:
            ws.cell(row=r_idx, column=1).font = TOTAL_FONT
            ws.cell(row=r_idx, column=2).font = TOTAL_FONT
    _autosize(ws)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def cash_flow_xlsx(cf, currency: str = "USD") -> io.BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = "Cash Flow"
    _write_header(ws, "Statement of Cash Flows (indirect)",
                  f"{cf.company_code} — {fmt_period(cf.period_start, cf.period_end)}", 2)
    _write_table_header(ws, 5, ["Line", f"Amount ({currency})"])
    rows = []
    for label, items, total_label, total in (
        ("Cash flows from operating activities", cf.operating, "Net cash from operating", cf.net_operating),
        ("Cash flows from investing activities", cf.investing, "Net cash from investing", cf.net_investing),
        ("Cash flows from financing activities", cf.financing, "Net cash from financing", cf.net_financing),
    ):
        rows.append([label, None])
        for it in items:
            rows.append([f"  {it.name}", float(it.amount)])
        rows.append([total_label, float(total)])
    rows.append(["Net change in cash", float(cf.net_change)])
    rows.append(["Opening cash", float(cf.opening_cash)])
    rows.append(["Closing cash", float(cf.closing_cash)])
    _write_rows(ws, 6, rows, number_cols=[2])
    _autosize(ws)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def trial_balance_xlsx(tb: dict, currency: str = "USD") -> io.BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = "Trial Balance"
    _write_header(ws, "Trial Balance",
                  f"{tb['company_code']} — {fmt_period(tb['period_start'], tb['period_end'])}", 4)
    _write_table_header(ws, 5, ["GL #", "Account", f"Debit ({currency})", f"Credit ({currency})"])
    rows = []
    for r in tb["rows"]:
        rows.append([
            r["gl"], r["name"] or "",
            float(r["debit"]) if r["debit"] else 0.0,
            float(r["credit"]) if r["credit"] else 0.0,
        ])
    rows.append(["", "TOTAL", float(tb["total_debit"]), float(tb["total_credit"])])
    _write_rows(ws, 6, rows, number_cols=[3, 4])
    # Bold total row
    total_row = 6 + len(rows) - 1
    for col in (1, 2, 3, 4):
        ws.cell(row=total_row, column=col).font = TOTAL_FONT
    _autosize(ws)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def ar_aging_xlsx(rows: list[dict], currency: str = "USD") -> io.BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = "AR Aging"
    _write_header(ws, "Accounts Receivable Aging", "", 6)
    _write_table_header(ws, 5, ["Customer ID", "Customer", "Invoice date", f"Amount ({currency})", "Days outstanding", "Bucket"])
    data = []
    for r in rows:
        data.append([r.get("customer_id"), r.get("name"), str(r.get("date") or ""),
                     float(r.get("amount_raw", 0)), int(r.get("days", 0)), r.get("bucket")])
    _write_rows(ws, 6, data, number_cols=[4, 5])
    _autosize(ws)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


# ---------- ESG -------------------------------------------------------------

def esg_report_xlsx(report) -> io.BytesIO:
    """Multi-sheet ESG workbook: Summary, Disclosures, Materiality, Narrative."""
    wb = Workbook()

    # ---- Summary sheet
    ws = wb.active
    ws.title = "Summary"
    _write_header(ws, "Sustainability (ESG) Summary",
                  f"{report.company_code} — {fmt_period(report.period_start, report.period_end)}", 2)
    _write_table_header(ws, 5, ["Metric", "Value"])
    sc = report.score
    sum_rows = [
        ["Overall ESG score", sc["overall"]],
        ["Grade", sc["grade"]],
        ["Coverage %", sc["coverage_pct"]],
        ["Reported / Catalogued", f"{sc['reported']} / {sc['catalogued']}"],
    ]
    for pillar, val in sc["by_pillar"].items():
        sum_rows.append([f"{pillar} pillar score", val])
    _write_rows(ws, 6, sum_rows)
    _autosize(ws)

    # ---- Disclosures sheet
    ws2 = wb.create_sheet("Disclosures")
    _write_header(ws2, "ESG Disclosures",
                  "GRI Standards 2021 + IFRS S1 + IFRS S2", 6)
    _write_table_header(ws2, 5, ["Code", "Framework", "Title", "Pillar", "Unit", "Value"])
    drows = []
    for d in report.disclosures:
        drows.append([
            d.code, d.framework, d.title, d.pillar, d.unit,
            float(d.value) if d.value is not None else None,
        ])
    _write_rows(ws2, 6, drows, number_cols=[6])
    _autosize(ws2)

    # ---- Materiality sheet
    ws3 = wb.create_sheet("Materiality")
    _write_header(ws3, "Material Topics — Double Materiality", "Pillar / impact / financial materiality", 4)
    _write_table_header(ws3, 5, ["Topic", "Pillar", "Stakeholder impact (1-5)", "Financial materiality (1-5)"])
    mrows = [[t["topic"], t["pillar"], t["impact"], t["financial"]] for t in report.materiality_topics]
    _write_rows(ws3, 6, mrows, number_cols=[3, 4])
    _autosize(ws3)

    # ---- Narrative sheet
    ws4 = wb.create_sheet("Narrative")
    _write_header(ws4, "Narrative disclosures",
                  "Governance, strategy, risk management, metrics & targets (IFRS S1/S2 four-pillar)", 2)
    _write_table_header(ws4, 5, ["Section", "Text"])
    nrows = [
        ["Letter from CEO",      report.narrative.get("letter_from_ceo", "")],
        ["Scope",                report.narrative.get("scope", "")],
        ["Governance",           report.narrative.get("governance", "")],
        ["Strategy",             report.narrative.get("strategy", "")],
        ["Risk management",      report.narrative.get("risk_management", "")],
        ["Targets & metrics",    report.narrative.get("targets_and_metrics", "")],
    ]
    _write_rows(ws4, 6, nrows)
    ws4.column_dimensions["B"].width = 90
    for r_idx in range(6, 6 + len(nrows)):
        ws4.cell(row=r_idx, column=2).alignment = Alignment(wrap_text=True, vertical="top")
        ws4.row_dimensions[r_idx].height = 60

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
