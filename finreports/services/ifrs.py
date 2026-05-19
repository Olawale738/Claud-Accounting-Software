"""
IFRS financial statement builders.

Pure(ish) functions that read from the legacy ocean_stream schema and return
structured dictionaries the views (and exporters) can consume.

Aligned with:
    IAS 1   - Presentation of Financial Statements (Statement of Financial Position, P&L, Equity)
    IAS 7   - Statement of Cash Flows (indirect method)
    IAS 8   - Accounting Policies
    IFRS 8  - Operating Segments
    IFRS 15 - Revenue from Contracts with Customers
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from . import db


# ---------- Data classes ---------------------------------------------------

@dataclass
class LineItem:
    name: str
    amount: float
    note_ref: Optional[int] = None


@dataclass
class StatementSection:
    title: str
    items: list[LineItem] = field(default_factory=list)
    subtotal_label: str = "Total"

    @property
    def subtotal(self) -> float:
        return sum(i.amount for i in self.items)


@dataclass
class BalanceSheet:
    company_code: str
    as_at: date
    assets: list[StatementSection] = field(default_factory=list)
    liabilities: list[StatementSection] = field(default_factory=list)
    equity: list[StatementSection] = field(default_factory=list)
    balanced: bool = False

    @property
    def total_assets(self) -> float:
        return sum(s.subtotal for s in self.assets)

    @property
    def total_liabilities(self) -> float:
        return sum(s.subtotal for s in self.liabilities)

    @property
    def total_equity(self) -> float:
        return sum(s.subtotal for s in self.equity)


@dataclass
class IncomeStatement:
    company_code: str
    period_start: date
    period_end: date
    revenue: list[LineItem] = field(default_factory=list)
    cost_of_sales: list[LineItem] = field(default_factory=list)
    operating_expenses: list[LineItem] = field(default_factory=list)
    other_income: list[LineItem] = field(default_factory=list)
    finance_costs: list[LineItem] = field(default_factory=list)
    tax_expense: list[LineItem] = field(default_factory=list)

    @property
    def total_revenue(self) -> float:
        return sum(i.amount for i in self.revenue)

    @property
    def gross_profit(self) -> float:
        return self.total_revenue - sum(i.amount for i in self.cost_of_sales)

    @property
    def operating_profit(self) -> float:
        return (
            self.gross_profit
            - sum(i.amount for i in self.operating_expenses)
            + sum(i.amount for i in self.other_income)
        )

    @property
    def profit_before_tax(self) -> float:
        return self.operating_profit - sum(i.amount for i in self.finance_costs)

    @property
    def profit_for_period(self) -> float:
        return self.profit_before_tax - sum(i.amount for i in self.tax_expense)


@dataclass
class CashFlow:
    company_code: str
    period_start: date
    period_end: date
    operating: list[LineItem] = field(default_factory=list)
    investing: list[LineItem] = field(default_factory=list)
    financing: list[LineItem] = field(default_factory=list)
    opening_cash: float = 0.0

    @property
    def net_operating(self) -> float:
        return sum(i.amount for i in self.operating)

    @property
    def net_investing(self) -> float:
        return sum(i.amount for i in self.investing)

    @property
    def net_financing(self) -> float:
        return sum(i.amount for i in self.financing)

    @property
    def net_change(self) -> float:
        return self.net_operating + self.net_investing + self.net_financing

    @property
    def closing_cash(self) -> float:
        return self.opening_cash + self.net_change


# ---------- Builders -------------------------------------------------------

def build_balance_sheet(company_code: str, as_at: date) -> BalanceSheet:
    """Statement of Financial Position per IAS 1.

    Reads the legacy trial_balance_bspl PL/SQL function. Items are bucketed
    by CoA category id (1-2 = assets, 3-4 = liabilities, 5-6 = equity).
    """
    bs = BalanceSheet(company_code=company_code, as_at=as_at)

    current_assets = StatementSection("Current assets")
    non_current_assets = StatementSection("Non-current assets")
    current_liab = StatementSection("Current liabilities")
    non_current_liab = StatementSection("Non-current liabilities")
    equity_section = StatementSection("Equity")

    # Use trial_balance_bspl which already aggregates by CoA category
    rows = db.query(
        "SELECT * FROM trial_balance_bspl(%s, %s, %s)",
        (company_code, str(as_at), str(as_at)),
    )
    for r in rows:
        cat_id = r[1] if len(r) > 1 else 0
        name = r[2] if len(r) > 2 else ""
        amt = float(r[4]) if len(r) > 4 and r[4] is not None else 0.0
        item = LineItem(name=name, amount=amt)
        try:
            cid = int(cat_id)
        except (TypeError, ValueError):
            cid = 0
        if cid == 1:
            current_assets.items.append(item)
        elif cid == 2:
            non_current_assets.items.append(item)
        elif cid == 3:
            current_liab.items.append(item)
        elif cid == 4:
            non_current_liab.items.append(item)
        elif cid in (5, 6):
            equity_section.items.append(item)

    bs.assets = [current_assets, non_current_assets]
    bs.liabilities = [current_liab, non_current_liab]
    bs.equity = [equity_section]
    bs.balanced = (
        abs(bs.total_assets - (bs.total_liabilities + bs.total_equity)) < 0.01
    )
    return bs


def build_income_statement(
    company_code: str, period_start: date, period_end: date
) -> IncomeStatement:
    """Statement of Profit or Loss per IAS 1 (function of expense)."""
    pl = IncomeStatement(
        company_code=company_code,
        period_start=period_start,
        period_end=period_end,
    )

    # transaction_list returns ranges of GL accounts; 4xxxxx = revenue, 5xxxxx = expenses
    rev_rows = db.query(
        "SELECT * FROM transaction_list(%s, 400000, 499999, %s, %s)",
        (company_code, str(period_start), str(period_end)),
    )
    exp_rows = db.query(
        "SELECT * FROM transaction_list(%s, 500000, 999999, %s, %s)",
        (company_code, str(period_start), str(period_end)),
    )
    for r in rev_rows:
        sub = r[1] if len(r) > 1 else ""
        amt = float(r[4]) if len(r) > 4 and r[4] is not None else 0.0
        pl.revenue.append(LineItem(name=sub or "Revenue", amount=amt))

    # Heuristic bucketing of expenses into COGS / OPEX / finance / tax by sub-category name
    for r in exp_rows:
        sub = (r[1] or "").lower() if len(r) > 1 else ""
        amt = float(r[4]) if len(r) > 4 and r[4] is not None else 0.0
        item = LineItem(name=r[1] or "Expense", amount=amt)
        if any(k in sub for k in ("cost of sales", "cogs", "direct cost")):
            pl.cost_of_sales.append(item)
        elif any(k in sub for k in ("interest", "finance cost")):
            pl.finance_costs.append(item)
        elif "tax" in sub:
            pl.tax_expense.append(item)
        else:
            pl.operating_expenses.append(item)

    return pl


def build_cash_flow(
    company_code: str, period_start: date, period_end: date, opening_cash: float = 0.0
) -> CashFlow:
    """Statement of Cash Flows per IAS 7 (indirect method)."""
    cf = CashFlow(
        company_code=company_code,
        period_start=period_start,
        period_end=period_end,
        opening_cash=opening_cash,
    )

    revenue = db.scalar(
        "SELECT COALESCE(SUM(amount),0) FROM ar_invoice_item "
        "WHERE company_code=%s AND debit_credit='debit'",
        (company_code,),
        default=0.0,
    )
    expenses = db.scalar(
        "SELECT COALESCE(SUM(amount),0) FROM ar_invoice_item "
        "WHERE company_code=%s AND debit_credit='credit'",
        (company_code,),
        default=0.0,
    )
    receipts = db.scalar(
        "SELECT COALESCE(SUM(amount),0) FROM ar_receipt_item "
        "WHERE company_code=%s",
        (company_code,),
        default=0.0,
    )
    net_profit = revenue - expenses
    ar_increase = revenue - receipts  # treat AR build-up as negative working-capital adjustment

    cf.operating = [
        LineItem("Profit for the period", net_profit),
        LineItem("Increase in trade receivables", -ar_increase),
    ]

    capex = db.scalar(
        "SELECT COALESCE(SUM(acquisition_cost),0) FROM fixed_assets WHERE company_code=%s",
        (company_code,),
        default=0.0,
    )
    cf.investing = [LineItem("Acquisition of fixed assets", -capex)]

    equity_in = db.scalar(
        "SELECT COALESCE(SUM(CASE WHEN debit_credit='credit' THEN amount ELSE 0 END),0) "
        "FROM journal_entry_item WHERE company_code=%s "
        "AND general_ledger_number BETWEEN 300000 AND 399999",
        (company_code,),
        default=0.0,
    )
    cf.financing = [LineItem("Issue of share capital", equity_in)]

    return cf


def build_trial_balance(
    company_code: str, period_start: date, period_end: date
) -> dict:
    """Trial balance as a structured dict (rows + totals)."""
    rows = db.query(
        "SELECT * FROM trial_balance_gl(%s, %s, %s)",
        (company_code, str(period_start), str(period_end)),
    )
    tb_rows = []
    total_dr = total_cr = 0.0
    for r in rows:
        gl = r[0]
        name = r[1] if len(r) > 1 else ""
        dr = float(r[2]) if len(r) > 2 and r[2] is not None else 0.0
        cr = float(r[3]) if len(r) > 3 and r[3] is not None else 0.0
        tb_rows.append({"gl": gl, "name": name, "debit": dr, "credit": cr})
        total_dr += dr
        total_cr += cr
    return {
        "company_code": company_code,
        "period_start": period_start,
        "period_end": period_end,
        "rows": tb_rows,
        "total_debit": total_dr,
        "total_credit": total_cr,
        "balanced": abs(total_dr - total_cr) < 0.01,
    }


def build_equity_movement(
    company_code: str, period_start: date, period_end: date
) -> dict:
    """Statement of Changes in Equity (IAS 1)."""
    opening = db.scalar(
        "SELECT COALESCE(SUM(CASE WHEN debit_credit='credit' THEN amount ELSE -amount END),0) "
        "FROM journal_entry_item WHERE company_code=%s "
        "AND general_ledger_number BETWEEN 300000 AND 399999 "
        "AND transaction_date < %s",
        (company_code, str(period_start)),
        default=0.0,
    )
    pl = build_income_statement(company_code, period_start, period_end)
    dividends = db.scalar(
        "SELECT COALESCE(SUM(amount),0) FROM journal_entry_item "
        "WHERE company_code=%s AND general_ledger_number=320000 "
        "AND transaction_date BETWEEN %s AND %s",
        (company_code, str(period_start), str(period_end)),
        default=0.0,
    )
    closing = opening + pl.profit_for_period - dividends
    return {
        "opening": opening,
        "profit": pl.profit_for_period,
        "dividends": dividends,
        "closing": closing,
    }


def build_notes(company_code: str, period_start: date, period_end: date) -> list[dict]:
    """Structured Notes to the Financial Statements (skeleton — extend per industry)."""
    return [
        {
            "ref": 1,
            "title": "Significant accounting policies",
            "body": (
                "These financial statements have been prepared in accordance with International "
                "Financial Reporting Standards (IFRS) as issued by the IASB. They are presented "
                "in the company's functional currency and prepared on a historical cost basis "
                "except where IFRS requires otherwise."
            ),
        },
        {
            "ref": 2,
            "title": "Revenue (IFRS 15)",
            "body": (
                "Revenue is recognised when control of goods or services is transferred to the "
                "customer at an amount that reflects the consideration the entity expects to be "
                "entitled to."
            ),
        },
        {
            "ref": 3,
            "title": "Property, plant and equipment (IAS 16)",
            "body": (
                "PPE is carried at cost less accumulated depreciation and impairment. "
                "Depreciation is calculated on a straight-line basis over the estimated useful "
                "life of each asset."
            ),
        },
        {
            "ref": 4,
            "title": "Trade and other receivables (IFRS 9)",
            "body": (
                "Trade receivables are measured at amortised cost, with expected credit losses "
                "recognised over the lifetime of the receivable using a provision matrix."
            ),
        },
        {
            "ref": 5,
            "title": "Financial instruments (IFRS 9)",
            "body": (
                "Financial assets are classified at amortised cost, FVOCI, or FVTPL on the "
                "basis of the business model and the contractual cash flow characteristics."
            ),
        },
        {
            "ref": 6,
            "title": "Income taxes (IAS 12)",
            "body": (
                "Income tax comprises current and deferred tax measured at substantively "
                "enacted rates."
            ),
        },
    ]
