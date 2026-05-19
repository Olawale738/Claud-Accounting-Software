"""
ReportLab PDF exporter for IFRS statements and ESG report.

Every function returns a BytesIO buffer ready to attach to an HttpResponse.
"""
from __future__ import annotations

import io
from datetime import date
from typing import Iterable

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, PageBreak,
)

from .common import BRAND_PRIMARY, BRAND_ACCENT, BRAND_GREY, fmt_money, fmt_period

APP_NAME = "Sage Pro — IFRS Accounting & ESG"


# ---------- internals -------------------------------------------------------

def _doc(buf: io.BytesIO) -> SimpleDocTemplate:
    return SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=1.5 * cm, rightMargin=1.5 * cm,
        topMargin=1.5 * cm, bottomMargin=1.5 * cm,
        title="Sage Pro Report",
    )


def _styles():
    base = getSampleStyleSheet()
    base.add(ParagraphStyle(
        "BrandTitle", parent=base["Title"],
        textColor=colors.HexColor(BRAND_PRIMARY), fontSize=20, leading=24, spaceAfter=4,
    ))
    base.add(ParagraphStyle(
        "BrandSub", parent=base["Heading2"],
        textColor=colors.HexColor("#444"), fontSize=11, spaceAfter=12,
    ))
    base.add(ParagraphStyle(
        "Section", parent=base["Heading3"],
        textColor=colors.HexColor(BRAND_PRIMARY), fontSize=12, spaceBefore=8, spaceAfter=4,
    ))
    return base


def _header(elements: list, styles, title: str, subtitle: str = "") -> None:
    elements.append(Paragraph(APP_NAME, styles["BrandSub"]))
    elements.append(Paragraph(title, styles["BrandTitle"]))
    if subtitle:
        elements.append(Paragraph(subtitle, styles["BrandSub"]))
    elements.append(Spacer(1, 6))


def _table(rows: list[list], col_widths: Iterable[float] | None = None, header_rows: int = 1) -> Table:
    t = Table(rows, colWidths=col_widths, repeatRows=header_rows)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, header_rows - 1), colors.HexColor(BRAND_PRIMARY)),
        ("TEXTCOLOR",  (0, 0), (-1, header_rows - 1), colors.white),
        ("FONTNAME",   (0, 0), (-1, header_rows - 1), "Helvetica-Bold"),
        ("FONTSIZE",   (0, 0), (-1, -1), 9),
        ("GRID",       (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, header_rows), (-1, -1),
            [colors.white, colors.HexColor(BRAND_GREY)]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


# ---------- IFRS statements -------------------------------------------------

def balance_sheet_pdf(bs, currency: str = "USD") -> io.BytesIO:
    buf = io.BytesIO()
    doc = _doc(buf)
    styles = _styles()
    elements: list = []
    _header(elements, styles,
            "Statement of Financial Position",
            f"{bs.company_code} — {fmt_period(bs.as_at, bs.as_at)}")

    def section_block(title: str, sections, total_label: str, total_value: float):
        elements.append(Paragraph(title, styles["Section"]))
        rows: list[list] = [["Line item", f"Amount ({currency})"]]
        for sec in sections:
            rows.append([f"  {sec.title}", ""])
            for it in sec.items:
                rows.append([f"    {it.name}", fmt_money(it.amount, currency)])
            rows.append([f"  Subtotal — {sec.title}", fmt_money(sec.subtotal, currency)])
        rows.append([total_label, fmt_money(total_value, currency)])
        elements.append(_table(rows, col_widths=[12 * cm, 5 * cm]))
        elements.append(Spacer(1, 8))

    section_block("Assets",      bs.assets,      "Total assets",      bs.total_assets)
    section_block("Liabilities", bs.liabilities, "Total liabilities", bs.total_liabilities)
    section_block("Equity",      bs.equity,      "Total equity",      bs.total_equity)
    elements.append(Spacer(1, 6))
    check = "Balanced" if bs.balanced else "Out of balance"
    elements.append(Paragraph(
        f"<b>Check:</b> {check} (A {fmt_money(bs.total_assets, currency)} "
        f"vs L+E {fmt_money(bs.total_liabilities + bs.total_equity, currency)})",
        styles["BodyText"]))
    doc.build(elements)
    buf.seek(0)
    return buf


def income_statement_pdf(pl, currency: str = "USD") -> io.BytesIO:
    buf = io.BytesIO()
    doc = _doc(buf)
    styles = _styles()
    elements: list = []
    _header(elements, styles,
            "Statement of Profit or Loss",
            f"{pl.company_code} — {fmt_period(pl.period_start, pl.period_end)}")
    rows = [["Line", f"Amount ({currency})"]]
    rows.append(["Revenue", fmt_money(pl.total_revenue, currency)])
    rows.append(["  Less: Cost of sales", fmt_money(-sum(i.amount for i in pl.cost_of_sales), currency)])
    rows.append(["Gross profit", fmt_money(pl.gross_profit, currency)])
    rows.append(["  Less: Operating expenses", fmt_money(-sum(i.amount for i in pl.operating_expenses), currency)])
    rows.append(["  Add: Other income", fmt_money(sum(i.amount for i in pl.other_income), currency)])
    rows.append(["Operating profit", fmt_money(pl.operating_profit, currency)])
    rows.append(["  Less: Finance costs", fmt_money(-sum(i.amount for i in pl.finance_costs), currency)])
    rows.append(["Profit before tax", fmt_money(pl.profit_before_tax, currency)])
    rows.append(["  Less: Income tax expense", fmt_money(-sum(i.amount for i in pl.tax_expense), currency)])
    rows.append(["Profit for the period", fmt_money(pl.profit_for_period, currency)])
    elements.append(_table(rows, col_widths=[12 * cm, 5 * cm]))
    doc.build(elements)
    buf.seek(0)
    return buf


def cash_flow_pdf(cf, currency: str = "USD") -> io.BytesIO:
    buf = io.BytesIO()
    doc = _doc(buf)
    styles = _styles()
    elements: list = []
    _header(elements, styles,
            "Statement of Cash Flows (indirect)",
            f"{cf.company_code} — {fmt_period(cf.period_start, cf.period_end)}")

    def block(title, items, total_label, total):
        elements.append(Paragraph(title, styles["Section"]))
        rows = [["Line", f"Amount ({currency})"]]
        for it in items:
            rows.append([f"  {it.name}", fmt_money(it.amount, currency)])
        rows.append([total_label, fmt_money(total, currency)])
        elements.append(_table(rows, col_widths=[12 * cm, 5 * cm]))
        elements.append(Spacer(1, 6))

    block("Cash flows from operating activities", cf.operating, "Net cash from operating", cf.net_operating)
    block("Cash flows from investing activities", cf.investing, "Net cash from investing", cf.net_investing)
    block("Cash flows from financing activities", cf.financing, "Net cash from financing", cf.net_financing)
    elements.append(Paragraph(
        f"<b>Net change in cash:</b> {fmt_money(cf.net_change, currency)} &nbsp; "
        f"<b>Closing cash:</b> {fmt_money(cf.closing_cash, currency)}",
        styles["BodyText"]))
    doc.build(elements)
    buf.seek(0)
    return buf


def trial_balance_pdf(tb: dict, currency: str = "USD") -> io.BytesIO:
    buf = io.BytesIO()
    doc = _doc(buf)
    styles = _styles()
    elements: list = []
    _header(elements, styles,
            "Trial Balance",
            f"{tb['company_code']} — {fmt_period(tb['period_start'], tb['period_end'])}")
    rows = [["GL #", "Account", f"Debit ({currency})", f"Credit ({currency})"]]
    for r in tb["rows"]:
        rows.append([
            str(r["gl"]),
            r["name"] or "",
            fmt_money(r["debit"], currency) if r["debit"] else "",
            fmt_money(r["credit"], currency) if r["credit"] else "",
        ])
    rows.append(["", "TOTAL",
                 fmt_money(tb["total_debit"], currency),
                 fmt_money(tb["total_credit"], currency)])
    elements.append(_table(rows, col_widths=[2.5 * cm, 8 * cm, 3.5 * cm, 3.5 * cm]))
    elements.append(Spacer(1, 6))
    elements.append(Paragraph(
        "Balanced" if tb["balanced"] else "Out of balance",
        styles["BodyText"]))
    doc.build(elements)
    buf.seek(0)
    return buf


# ---------- ESG -------------------------------------------------------------

def esg_report_pdf(report, currency: str = "USD") -> io.BytesIO:
    buf = io.BytesIO()
    doc = _doc(buf)
    styles = _styles()
    elements: list = []
    _header(elements, styles,
            "Sustainability (ESG) Report",
            f"{report.company_code} — {fmt_period(report.period_start, report.period_end)}")

    # Executive summary
    elements.append(Paragraph("Executive summary", styles["Section"]))
    elements.append(Paragraph(report.narrative.get("letter_from_ceo", ""), styles["BodyText"]))
    elements.append(Spacer(1, 6))

    # Scoring
    elements.append(Paragraph("ESG performance summary", styles["Section"]))
    sc = report.score
    rows = [
        ["Metric", "Value"],
        ["Overall ESG score", f"{sc['overall']} / 100"],
        ["Grade", sc["grade"]],
        ["Disclosure coverage", f"{sc['coverage_pct']}%"],
        ["Disclosures reported", f"{sc['reported']} of {sc['catalogued']}"],
    ]
    for pillar, val in sc["by_pillar"].items():
        rows.append([f"  {pillar} pillar", f"{val}%"])
    elements.append(_table(rows, col_widths=[10 * cm, 5 * cm]))
    elements.append(Spacer(1, 8))

    # Materiality
    elements.append(Paragraph("Material topics", styles["Section"]))
    mt_rows = [["Topic", "Pillar", "Stakeholder impact (1-5)", "Financial materiality (1-5)"]]
    for t in report.materiality_topics:
        mt_rows.append([t["topic"], t["pillar"], str(t["impact"]), str(t["financial"])])
    elements.append(_table(mt_rows, col_widths=[7 * cm, 3.5 * cm, 3.5 * cm, 3.5 * cm]))
    elements.append(Spacer(1, 8))

    # Disclosures by pillar
    for pillar in ("Environmental", "Social", "Governance", "Economic"):
        ds = [d for d in report.disclosures if d.pillar == pillar]
        if not ds:
            continue
        elements.append(Paragraph(f"{pillar} disclosures", styles["Section"]))
        rows = [["Code", "Framework", "Disclosure", "Value", "Unit", "Status"]]
        for d in ds:
            rows.append([
                d.code, d.framework, d.title,
                "" if d.value is None else f"{d.value:,.2f}",
                d.unit, "Reported" if d.has_data else "—",
            ])
        elements.append(_table(rows, col_widths=[2.5 * cm, 1.8 * cm, 6.5 * cm, 2.4 * cm, 1.8 * cm, 2 * cm]))
        elements.append(Spacer(1, 6))

    # Governance narrative
    elements.append(PageBreak())
    elements.append(Paragraph("Governance, strategy, risk and metrics", styles["Section"]))
    for k in ("scope", "governance", "strategy", "risk_management", "targets_and_metrics"):
        title = k.replace("_", " ").title()
        elements.append(Paragraph(f"<b>{title}.</b> {report.narrative.get(k, '')}", styles["BodyText"]))
        elements.append(Spacer(1, 4))

    doc.build(elements)
    buf.seek(0)
    return buf
