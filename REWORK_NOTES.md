# Sage Pro Rework Notes

This document describes the rework applied to the original *Aetheryon Accounting Software* (`finreports` app).

## Goals

> Build complete IFRS Sage Pro Accounting software with ESG REPORT well structured;
> PDF and EXCEL generation, with ERP, CRM and AI assistant integration.

## What was already there

The original codebase had:
- 35+ tables mapped read-only (`managed = False`) against a PostgreSQL `ocean_stream` schema
- IFRS reports (Balance Sheet, P&L, Cash Flow, Trial Balance, GL, Notes) built on PL/SQL functions (`trial_balance_bspl`, `transaction_list`, `trial_balance_gl`)
- ERP-style modules: AR/AP, sales orders, purchase orders, inventory, fixed assets, vendors, customers, payroll
- Multi-company, consolidation, dimensions, IFRS 8 segments, IFRS 15 rev rec, workflows, audit
- GRI 1/2/3 templates (light)
- A single basic ReportLab PDF helper (`pdf_export.py`)
- ~1,744 lines in `views.py` (raw SQL, mixed concerns)

## What was missing — and is now added

| Gap | Reworked into |
|-----|---------------|
| No Excel output | `finreports/exporters/excel.py` (openpyxl, multi-sheet) |
| Basic PDFs | `finreports/exporters/pdf.py` (branded, ReportLab) |
| No structured IFRS engine | `finreports/services/ifrs.py` (typed dataclasses + builders) |
| No structured ESG | `finreports/services/esg.py` (GRI 2021 + IFRS S1 + IFRS S2) |
| No AI assistant | `finreports/services/ai.py` (Anthropic Claude, graceful fallback) |
| No CRM | `finreports/views_crm.py` + Lead / Opportunity / Activity models |
| No data capture for ESG | `models_extension.ESGDataPoint` + `/esg/data/new/` form |
| Settings hard-coded | env-driven `.env.example` + `os.environ` reads |
| 1,744-line `views.py` | Split into `views_*.py` per concern (existing views.py left intact for backward compatibility) |

## New architecture

```
finreports/
├── services/                   # Reworked business logic (pure-ish)
│   ├── db.py                   # Cursor wrapper, ocean_stream search_path
│   ├── fx.py                   # Currency conversion + formatting
│   ├── ifrs.py                 # IAS 1 / IAS 7 statement builders
│   ├── esg.py                  # GRI + IFRS S1/S2 disclosure catalogue
│   └── ai.py                   # Anthropic Claude wrapper
├── exporters/                  # Document generation
│   ├── pdf.py                  # ReportLab — branded statements + ESG
│   ├── excel.py                # openpyxl — formula-friendly workbooks
│   └── common.py               # Shared formatting (colours, money, period)
├── models_extension.py         # Managed Django models (CRM, ESG, AI)
├── views_crm.py                # CRM dashboard / leads / opportunities
├── views_esg.py                # ESG v2 dashboard + PDF/XLSX/AI narrative
├── views_ai.py                 # AI chat + journal suggest + anomaly scan
├── views_exports.py            # New PDF + Excel endpoints for IFRS reports
├── migrations/
│   └── 0002_sage_pro_rework.py # CRM/ESG/AI tables
├── templates/finreports/
│   ├── crm/                    # New CRM screens
│   ├── esg/                    # ESG dashboard + data entry
│   └── ai/                     # Chat, journal suggester, anomaly scan
├── views.py                    # Legacy (untouched)
├── urls.py                     # UPDATED — new routes appended
└── pdf_export.py               # Legacy (untouched)
```

## URL map — new routes

```
ESG (structured)
  /finreports/esg/                       Dashboard with GRI + IFRS S1/S2
  /finreports/esg/data/new/              Data-point capture form
  /finreports/esg/pdf/?year=YYYY         Download PDF
  /finreports/esg/excel/?year=YYYY       Download multi-sheet Excel
  /finreports/esg/ai-narrative/          AI-generated sustainability commentary
  /finreports/esg/snapshot/              Save report snapshot for audit

CRM
  /finreports/crm/                       Pipeline dashboard
  /finreports/crm/leads/                 Lead list
  /finreports/crm/leads/new/             New lead
  /finreports/crm/leads/<id>/            Lead detail + convert + activities
  /finreports/crm/opportunities/         Pipeline list
  /finreports/crm/opportunities/new/     New opportunity
  /finreports/crm/opportunities/<id>/    Opportunity detail + stage updates
  /finreports/crm/activities/new/        Log an activity (POST)

AI Assistant (Anthropic Claude)
  /finreports/ai/                        Chat interface
  /finreports/ai/<conv_id>/              Conversation thread
  /finreports/ai/send/                   POST chat message
  /finreports/ai/journal/                Journal entry suggester
  /finreports/ai/anomaly-scan/           Scan recent journals for anomalies
  /finreports/ai/pl-narrative/           Generate Director's commentary

Structured exporters (replace legacy pdf_export.py)
  /finreports/export/bs/pdf/   .../pl/pdf/   .../cf/pdf/   .../tb/pdf/
  /finreports/export/bs/xlsx/  .../pl/xlsx/  .../cf/xlsx/  .../tb/xlsx/
  All accept ?start=YYYY-MM-DD&end=YYYY-MM-DD
```

## Setup

```bash
# 1. Install deps (use a virtualenv)
pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# edit ANTHROPIC_API_KEY, DB credentials, etc.

# 3. Run the new migration (creates CRM / ESG / AI tables)
python manage.py migrate

# 4. Run
python manage.py runserver
# Visit http://127.0.0.1:8000/finreports/
# - /finreports/esg/   - new ESG dashboard
# - /finreports/crm/   - new CRM dashboard
# - /finreports/ai/    - AI assistant
```

## Backward compatibility

- All legacy URLs continue to work — the original `views.py`, `urls.py` (pre-existing routes), `pdf_export.py`, GRI templates and the read-only models against `ocean_stream` are untouched.
- The rework is purely **additive** in code terms; the only edits to existing files are:
  - `urls.py` — appended new routes at the bottom
  - `settings.py` — env-driven config + Anthropic settings (defaults unchanged)
- A second migration (`0002_sage_pro_rework.py`) creates only the new Django-managed tables (Lead, Opportunity, Activity, ESGDataPoint, ESGFramework, ESGReportSnapshot, AIConversation, AIMessage). It does not touch any `ocean_stream` table.

## IFRS coverage

The reworked `services/ifrs.py` produces structured objects aligned with:
- **IAS 1** — Statement of Financial Position (current/non-current), Statement of Profit or Loss (by function), Statement of Changes in Equity
- **IAS 7** — Statement of Cash Flows (indirect method)
- **IAS 8** — Accounting policies (in notes)
- **IAS 12** — Income taxes (heuristic bucketing in P&L)
- **IFRS 8** — Operating Segments (existing `segment_report` view)
- **IFRS 9** — Financial instruments (in notes)
- **IFRS 15** — Revenue (existing `revrec` views + notes)
- **IFRS 16** — Leases (not yet — recommended next iteration)

## ESG coverage

`services/esg.py` ships a catalogue of **25 disclosures** covering:
- **GRI Standards 2021** — GRI 2 General Disclosures, GRI 3 Material Topics, GRI 201/205/207, GRI 302/303/305/306, GRI 401/403/405
- **IFRS S1** — General Requirements for Disclosure of Sustainability-related Financial Information (governance / strategy / risk management / metrics)
- **IFRS S2** — Climate-related Disclosures (Scope 1/2/3 emissions, transition plan, governance)
- **Double-materiality matrix** — stakeholder vs financial materiality (extendable per company)
- **Scoring** — weighted pillar score → letter grade (A–E)

## AI capabilities

`services/ai.py` (Anthropic Claude):
- `chat(history, msg)` — general finance/IFRS Q&A with conversation history
- `suggest_journal_entry(desc, currency)` — returns balanced JE lines + explanation
- `detect_anomalies(transactions)` — flags suspicious journal lines
- `narrative_for_report(report, kind)` — auto-writes IFRS or ESG commentary

Gracefully degrades when `ANTHROPIC_API_KEY` is unset or the `anthropic` SDK is not installed.
