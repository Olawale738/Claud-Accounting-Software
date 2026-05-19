"""
Smoke test for the Sage Pro rework — runs without touching the database.

Verifies that:
  - all new modules import cleanly
  - PDF and Excel exporters can produce a non-empty buffer from a synthetic IFRS
    statement and ESG report
  - the AI service degrades gracefully when no API key is set

Run from the project root:
    python scripts/smoke_test.py
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

# Ensure the project root is on sys.path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Bare-minimum Django settings stub so the modules can import their
# Django dependencies (settings, models). We don't need a real database
# for this smoke test — only the dataclasses and exporters.
import django  # noqa: E402
from django.conf import settings  # noqa: E402

if not settings.configured:
    settings.configure(
        DEBUG=True,
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        INSTALLED_APPS=["django.contrib.contenttypes", "django.contrib.auth"],
        USE_TZ=True,
        ANTHROPIC_API_KEY="",
        ANTHROPIC_MODEL="claude-sonnet-4-5",
    )
    django.setup()


# -------- exercise the services & exporters with synthetic data ----------

def _fake_balance_sheet():
    from finreports.services.ifrs import BalanceSheet, StatementSection, LineItem
    bs = BalanceSheet(company_code="US001", as_at=date(2025, 12, 31))
    bs.assets = [
        StatementSection("Non-current assets", items=[
            LineItem("Property, plant & equipment", 500_000),
            LineItem("Intangible assets", 80_000),
        ]),
        StatementSection("Current assets", items=[
            LineItem("Inventory", 120_000),
            LineItem("Trade receivables", 240_000),
            LineItem("Cash & equivalents", 90_000),
        ]),
    ]
    bs.liabilities = [
        StatementSection("Non-current liabilities", items=[LineItem("Long-term borrowings", 200_000)]),
        StatementSection("Current liabilities", items=[
            LineItem("Trade payables", 110_000),
            LineItem("Income tax payable", 45_000),
        ]),
    ]
    bs.equity = [StatementSection("Equity", items=[
        LineItem("Share capital", 300_000),
        LineItem("Retained earnings", 375_000),
    ])]
    bs.balanced = abs(bs.total_assets - (bs.total_liabilities + bs.total_equity)) < 0.01
    return bs


def _fake_income_statement():
    from finreports.services.ifrs import IncomeStatement, LineItem
    pl = IncomeStatement(
        company_code="US001",
        period_start=date(2025, 1, 1), period_end=date(2025, 12, 31),
    )
    pl.revenue = [LineItem("Product sales", 1_200_000), LineItem("Services", 350_000)]
    pl.cost_of_sales = [LineItem("Cost of sales", 720_000)]
    pl.operating_expenses = [LineItem("Salaries & wages", 280_000), LineItem("Rent & utilities", 60_000)]
    pl.finance_costs = [LineItem("Interest expense", 25_000)]
    pl.tax_expense = [LineItem("Income tax expense", 90_000)]
    return pl


def _fake_cash_flow():
    from finreports.services.ifrs import CashFlow, LineItem
    cf = CashFlow(
        company_code="US001",
        period_start=date(2025, 1, 1), period_end=date(2025, 12, 31),
        opening_cash=50_000,
    )
    cf.operating = [LineItem("Profit for the period", 375_000), LineItem("Working capital changes", -45_000)]
    cf.investing = [LineItem("Purchase of PPE", -100_000)]
    cf.financing = [LineItem("Loan drawdown", 80_000)]
    return cf


def _fake_trial_balance():
    return {
        "company_code": "US001",
        "period_start": date(2025, 1, 1),
        "period_end": date(2025, 12, 31),
        "rows": [
            {"gl": 100000, "name": "Cash",              "debit": 90_000, "credit": 0},
            {"gl": 110000, "name": "Receivables",       "debit": 240_000, "credit": 0},
            {"gl": 200000, "name": "Trade payables",    "debit": 0, "credit": 110_000},
            {"gl": 300000, "name": "Share capital",     "debit": 0, "credit": 300_000},
            {"gl": 400000, "name": "Revenue",           "debit": 0, "credit": 1_550_000},
            {"gl": 500000, "name": "Cost of sales",     "debit": 720_000, "credit": 0},
        ],
        "total_debit": 1_050_000, "total_credit": 1_960_000,
        "balanced": False,
    }


def _fake_esg():
    from finreports.services.esg import ESGReport, Disclosure
    rep = ESGReport(company_code="US001", period_start=date(2025, 1, 1), period_end=date(2025, 12, 31))
    rep.disclosures = [
        Disclosure("GRI 305-1", "Scope 1 emissions", "GRI", "Environmental", "tCO2e", 1_200, "Office + fleet", True),
        Disclosure("IFRS S2-29(b)", "Scope 2 emissions", "IFRS S2", "Environmental", "tCO2e", 850, "Grid electricity", True),
        Disclosure("GRI 2-7", "Total employees", "GRI", "Social", "FTE", 142, "As at FY end", True),
        Disclosure("GRI 405-1", "Diversity of governance bodies", "GRI", "Social", "%", 33.3, "Board gender split", True),
        Disclosure("IFRS S1-27", "Sustainability oversight by governance", "IFRS S1", "Governance", "—", None, "", False),
    ]
    rep.materiality_topics = [
        {"topic": "GHG emissions", "impact": 5, "financial": 5, "pillar": "Environmental"},
        {"topic": "Workforce safety", "impact": 4, "financial": 3, "pillar": "Social"},
    ]
    rep.narrative = {
        "letter_from_ceo": "Sustainability is core to our strategy.",
        "scope": "FY 2025 sustainability report aligned with GRI + IFRS S1/S2.",
        "governance": "Board oversight via Audit & Risk Committee.",
        "strategy": "50% Scope 1+2 reduction by 2030.",
        "risk_management": "Climate scenarios 1.5°C / 2°C / 3°C.",
        "targets_and_metrics": "Absolute + intensity emissions metrics.",
    }
    rep.score = {
        "overall": 72.0, "grade": "B", "coverage_pct": 80.0, "reported": 4, "catalogued": 5,
        "by_pillar": {"Environmental": 100.0, "Social": 100.0, "Governance": 0.0, "Economic": 0.0},
    }
    return rep


def main() -> int:
    print("Sage Pro smoke test")
    print("=" * 60)

    # --- imports
    from finreports.services import db, fx, ifrs, esg, ai  # noqa: F401
    from finreports.exporters import pdf as pdf_exp, excel as xl_exp, common  # noqa: F401
    print("✓ services + exporters import")

    # --- exporters
    bs = _fake_balance_sheet()
    pl = _fake_income_statement()
    cf = _fake_cash_flow()
    tb = _fake_trial_balance()
    er = _fake_esg()

    files = {
        "balance_sheet.pdf":  pdf_exp.balance_sheet_pdf(bs).getvalue(),
        "balance_sheet.xlsx": xl_exp.balance_sheet_xlsx(bs).getvalue(),
        "income_statement.pdf":  pdf_exp.income_statement_pdf(pl).getvalue(),
        "income_statement.xlsx": xl_exp.income_statement_xlsx(pl).getvalue(),
        "cash_flow.pdf":  pdf_exp.cash_flow_pdf(cf).getvalue(),
        "cash_flow.xlsx": xl_exp.cash_flow_xlsx(cf).getvalue(),
        "trial_balance.pdf":  pdf_exp.trial_balance_pdf(tb).getvalue(),
        "trial_balance.xlsx": xl_exp.trial_balance_xlsx(tb).getvalue(),
        "esg.pdf":  pdf_exp.esg_report_pdf(er).getvalue(),
        "esg.xlsx": xl_exp.esg_report_xlsx(er).getvalue(),
    }
    outdir = ROOT / "scripts" / "out"
    outdir.mkdir(exist_ok=True)
    for name, data in files.items():
        if not data:
            print(f"✗ {name}: 0 bytes")
            return 1
        (outdir / name).write_bytes(data)
        print(f"✓ {name}  ({len(data):,} bytes)")

    # --- IFRS calculations
    print()
    print("Balance check:")
    print(f"  Total assets         = {bs.total_assets:,.2f}")
    print(f"  Total L + E          = {bs.total_liabilities + bs.total_equity:,.2f}")
    print(f"  Balanced             = {bs.balanced}")
    print(f"  Gross profit         = {pl.gross_profit:,.2f}")
    print(f"  Operating profit     = {pl.operating_profit:,.2f}")
    print(f"  Profit for period    = {pl.profit_for_period:,.2f}")
    print(f"  Net change in cash   = {cf.net_change:,.2f}")
    print(f"  Closing cash         = {cf.closing_cash:,.2f}")
    print(f"  ESG overall score    = {er.score['overall']}")

    # --- AI graceful fallback (no key set)
    print()
    print("AI graceful fallback:")
    out = ai.chat([], "Hello")
    print(f"  ai.chat returned ok={out['ok']}, has error={bool(out['error'])}")
    out = ai.suggest_journal_entry("Paid $1,200 office rent in cash")
    print(f"  ai.suggest_journal_entry returned ok={out['ok']}, lines={len(out['lines'])}")

    print()
    print(f"All artefacts written to: {outdir}")
    print("✓ Smoke test complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
