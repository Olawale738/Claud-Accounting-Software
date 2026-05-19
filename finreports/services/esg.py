"""
Structured ESG / Sustainability reporting service.

Covers:
    GRI Standards 2021       - GRI 1 Foundation, GRI 2 General Disclosures, GRI 3 Material Topics
    IFRS S1                  - General Requirements for Disclosure of Sustainability-related Financial Information
    IFRS S2                  - Climate-related Disclosures (TCFD-aligned)

The service produces a deterministic, well-structured report object that can be
rendered to HTML, PDF or Excel by the exporters layer. Inputs are read from the
financial DB where possible (employees, payroll, revenue, fixed assets) and from
the ESGDataPoint Django model for everything else (Scope 1/2/3 emissions, water,
waste, gender ratios, board composition, etc.).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from . import db


# ---------- Disclosure catalogue --------------------------------------------

# A non-exhaustive but representative catalogue of disclosures that the ESG report
# attempts to cover. Each entry is a (code, title, framework, pillar, unit) tuple.
DISCLOSURE_CATALOGUE: list[tuple[str, str, str, str, str]] = [
    # Environmental
    ("GRI 302-1", "Energy consumption within the organisation", "GRI",     "Environmental", "kWh"),
    ("GRI 303-3", "Water withdrawal",                           "GRI",     "Environmental", "m³"),
    ("GRI 305-1", "Direct (Scope 1) GHG emissions",             "GRI",     "Environmental", "tCO2e"),
    ("GRI 305-2", "Energy indirect (Scope 2) GHG emissions",    "GRI",     "Environmental", "tCO2e"),
    ("GRI 305-3", "Other indirect (Scope 3) GHG emissions",     "GRI",     "Environmental", "tCO2e"),
    ("GRI 306-3", "Waste generated",                            "GRI",     "Environmental", "tonnes"),
    ("IFRS S2-29(a)", "Scope 1 emissions",                      "IFRS S2", "Environmental", "tCO2e"),
    ("IFRS S2-29(b)", "Scope 2 emissions (location-based)",     "IFRS S2", "Environmental", "tCO2e"),
    ("IFRS S2-29(c)", "Scope 3 emissions",                      "IFRS S2", "Environmental", "tCO2e"),
    ("IFRS S2-21",    "Climate-related risks and opportunities","IFRS S2", "Environmental", "—"),
    ("IFRS S2-22",    "Climate transition plan",                "IFRS S2", "Environmental", "—"),

    # Social
    ("GRI 2-7",   "Employees (total headcount)",                "GRI",     "Social",        "FTE"),
    ("GRI 401-1", "New employee hires and turnover",            "GRI",     "Social",        "%"),
    ("GRI 403-9", "Work-related injuries (LTIFR)",              "GRI",     "Social",        "per 1M hrs"),
    ("GRI 405-1", "Diversity of governance bodies",             "GRI",     "Social",        "%"),
    ("GRI 405-2", "Gender pay ratio",                           "GRI",     "Social",        "ratio"),
    ("IFRS S1-29","Workforce composition",                      "IFRS S1", "Social",        "FTE"),

    # Governance
    ("GRI 2-9",   "Governance structure and composition",        "GRI",     "Governance",    "—"),
    ("GRI 2-12",  "Role of highest governance body in oversight","GRI",     "Governance",    "—"),
    ("GRI 205-2", "Anti-corruption training coverage",           "GRI",     "Governance",    "%"),
    ("IFRS S1-27","Sustainability oversight by governance body", "IFRS S1", "Governance",    "—"),
    ("IFRS S2-6", "Climate governance",                         "IFRS S2", "Governance",    "—"),

    # Economic (cross-cutting)
    ("GRI 201-1", "Direct economic value generated and distributed", "GRI", "Economic",     "currency"),
    ("GRI 207-4", "Country-by-country tax reporting",           "GRI",     "Economic",     "currency"),
]


# ---------- Data classes ----------------------------------------------------

@dataclass
class Disclosure:
    code: str
    title: str
    framework: str        # GRI / IFRS S1 / IFRS S2
    pillar: str           # Environmental / Social / Governance / Economic
    unit: str
    value: Optional[float] = None
    narrative: str = ""
    has_data: bool = False

    @property
    def status(self) -> str:
        if self.has_data:
            return "reported"
        return "not_reported"


@dataclass
class ESGReport:
    company_code: str
    period_start: date
    period_end: date
    disclosures: list[Disclosure] = field(default_factory=list)
    materiality_topics: list[dict] = field(default_factory=list)
    narrative: dict = field(default_factory=dict)
    score: dict = field(default_factory=dict)

    @property
    def reported_count(self) -> int:
        return sum(1 for d in self.disclosures if d.has_data)

    @property
    def coverage_pct(self) -> float:
        if not self.disclosures:
            return 0.0
        return 100.0 * self.reported_count / len(self.disclosures)


# ---------- Builder ---------------------------------------------------------

def build_esg_report(
    company_code: str, period_start: date, period_end: date
) -> ESGReport:
    """Assemble a structured ESG report from financial DB + ESGDataPoint."""
    report = ESGReport(
        company_code=company_code,
        period_start=period_start,
        period_end=period_end,
    )

    # ---- Pull what we can from the financial DB --------------------------
    revenue = db.scalar(
        "SELECT COALESCE(SUM(amount),0) FROM ar_invoice_item "
        "WHERE company_code=%s AND debit_credit='debit'",
        (company_code,),
        default=0.0,
    )
    payroll = db.scalar(
        "SELECT COALESCE(SUM(salary),0) FROM employee_salaries WHERE company_code=%s",
        (company_code,),
        default=0.0,
    )
    headcount = db.scalar(
        "SELECT COUNT(*) FROM employee_names WHERE company_code=%s",
        (company_code,),
        default=0,
    )
    tax_paid = db.scalar(
        "SELECT COALESCE(SUM(output_tax - input_tax),0) FROM tax_returns "
        "WHERE company_code=%s AND status='filed'",
        (company_code,),
        default=0.0,
    )

    # ---- Pull any qualitative/quantitative ESG data points stored in our extension models
    try:
        from finreports.models_extension import ESGDataPoint
        dp_map = {
            (d.disclosure_code, d.year): d
            for d in ESGDataPoint.objects.filter(
                company_code=company_code, year=period_end.year
            )
        }
    except Exception:
        dp_map = {}

    economic_distributed = payroll + tax_paid  # simplistic GRI 201-1 proxy

    # ---- Build the disclosure list --------------------------------------
    auto_values = {
        "GRI 201-1": economic_distributed,
        "GRI 207-4": tax_paid,
        "GRI 2-7":   headcount,
        "IFRS S1-29": headcount,
    }

    for code, title, framework, pillar, unit in DISCLOSURE_CATALOGUE:
        value: Optional[float] = None
        narrative = ""
        has = False
        if code in auto_values and auto_values[code] not in (None, 0):
            value = float(auto_values[code])
            narrative = "Derived from financial DB."
            has = True
        dp = dp_map.get((code, period_end.year))
        if dp:
            value = float(dp.value) if dp.value is not None else value
            narrative = dp.narrative or narrative
            has = True
        report.disclosures.append(
            Disclosure(
                code=code, title=title, framework=framework,
                pillar=pillar, unit=unit, value=value,
                narrative=narrative, has_data=has,
            )
        )

    # ---- Materiality matrix (placeholder topics until business defines them)
    report.materiality_topics = [
        {"topic": "Climate change & GHG emissions",      "impact": 5, "financial": 5, "pillar": "Environmental"},
        {"topic": "Water stewardship",                   "impact": 3, "financial": 2, "pillar": "Environmental"},
        {"topic": "Employee diversity & inclusion",      "impact": 4, "financial": 3, "pillar": "Social"},
        {"topic": "Occupational health & safety",        "impact": 4, "financial": 3, "pillar": "Social"},
        {"topic": "Data privacy & cybersecurity",        "impact": 4, "financial": 4, "pillar": "Governance"},
        {"topic": "Anti-corruption",                     "impact": 5, "financial": 4, "pillar": "Governance"},
        {"topic": "Tax transparency",                    "impact": 3, "financial": 3, "pillar": "Economic"},
    ]

    # ---- Narrative skeleton (overridable per company) -------------------
    report.narrative = {
        "letter_from_ceo": (
            "We continue to embed sustainability into our strategy, governance and "
            "operating decisions, aligned with GRI Standards and the IFRS Sustainability "
            "Disclosure Standards."
        ),
        "scope": (
            "This report covers the operations of the reporting entity for the financial "
            f"year ended {period_end:%d %B %Y} and is prepared with reference to GRI Standards "
            "2021, IFRS S1 General Requirements and IFRS S2 Climate-related Disclosures."
        ),
        "governance": (
            "The Board oversees sustainability matters via the Audit & Risk Committee; "
            "management's Sustainability Steering Committee meets quarterly to review KPIs "
            "and progress against targets."
        ),
        "strategy": (
            "Our sustainability strategy is centred on emissions reduction (Scope 1+2 by "
            "50% by 2030), workforce equity, and resilient governance."
        ),
        "risk_management": (
            "Climate-related risks are assessed under scenarios 1.5°C, 2°C and 3°C using a "
            "10-year horizon, integrated with the enterprise risk register."
        ),
        "targets_and_metrics": (
            "We disclose absolute and intensity metrics for emissions, water and waste, "
            "and track diversity, training hours, and anti-corruption coverage."
        ),
    }

    # ---- ESG score (0-100) — coverage * weighted-pillar quality -----------
    pillar_weights = {"Environmental": 0.35, "Social": 0.25, "Governance": 0.25, "Economic": 0.15}
    pillar_score = {p: 0.0 for p in pillar_weights}
    pillar_total = {p: 0 for p in pillar_weights}
    for d in report.disclosures:
        pillar_total[d.pillar] = pillar_total.get(d.pillar, 0) + 1
        if d.has_data:
            pillar_score[d.pillar] = pillar_score.get(d.pillar, 0) + 1
    pillar_pct = {
        p: (100.0 * pillar_score[p] / pillar_total[p]) if pillar_total.get(p) else 0
        for p in pillar_weights
    }
    overall = sum(pillar_pct[p] * pillar_weights[p] for p in pillar_weights)
    grade = (
        "A" if overall >= 85 else
        "B" if overall >= 70 else
        "C" if overall >= 50 else
        "D" if overall >= 30 else
        "E"
    )
    report.score = {
        "overall": round(overall, 1),
        "grade": grade,
        "by_pillar": {p: round(v, 1) for p, v in pillar_pct.items()},
        "coverage_pct": round(report.coverage_pct, 1),
        "reported": report.reported_count,
        "catalogued": len(report.disclosures),
    }
    return report
