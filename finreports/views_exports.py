"""
Export endpoints — IFRS statements in PDF + Excel (the reworked exporters layer).

These replace the basic functions in pdf_export.py with the structured
ifrs / esg services and the new exporters package.
"""
from __future__ import annotations

from datetime import date

from django.http import HttpResponse

from finreports.decorators import ROLE_ADMIN, ROLE_MANAGER, require_roles
from finreports.exporters import pdf as pdf_exporter
from finreports.exporters import excel as xl_exporter
from finreports.services import ifrs

COMPANY = "US001"
PDF_TYPE   = "application/pdf"
XLSX_TYPE  = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _period(request) -> tuple[date, date]:
    today = date.today()
    try:
        s = request.GET.get("start")
        e = request.GET.get("end")
        start = date.fromisoformat(s) if s else date(today.year, 1, 1)
        end = date.fromisoformat(e) if e else today
        if start > end:
            start, end = end, start
        return start, end
    except ValueError:
        return date(today.year, 1, 1), today


def _currency(request) -> str:
    return request.COOKIES.get("aetheryon_currency", "NGN")


def _send(buf, filename: str, mime: str) -> HttpResponse:
    r = HttpResponse(buf.getvalue(), content_type=mime)
    r["Content-Disposition"] = f'attachment; filename="{filename}"'
    return r


# ---------- PDF (new structured exporters) ----------------------------------

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def bs_pdf_v2(request):
    _, end = _period(request)
    bs = ifrs.build_balance_sheet(COMPANY, end)
    return _send(pdf_exporter.balance_sheet_pdf(bs, _currency(request)),
                 f"Balance_Sheet_{end:%Y%m%d}.pdf", PDF_TYPE)


@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def pl_pdf_v2(request):
    start, end = _period(request)
    pl = ifrs.build_income_statement(COMPANY, start, end)
    return _send(pdf_exporter.income_statement_pdf(pl, _currency(request)),
                 f"Profit_Loss_{start:%Y%m%d}_{end:%Y%m%d}.pdf", PDF_TYPE)


@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def cf_pdf_v2(request):
    start, end = _period(request)
    cf = ifrs.build_cash_flow(COMPANY, start, end)
    return _send(pdf_exporter.cash_flow_pdf(cf, _currency(request)),
                 f"Cash_Flow_{start:%Y%m%d}_{end:%Y%m%d}.pdf", PDF_TYPE)


@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def tb_pdf_v2(request):
    start, end = _period(request)
    tb = ifrs.build_trial_balance(COMPANY, start, end)
    return _send(pdf_exporter.trial_balance_pdf(tb, _currency(request)),
                 f"Trial_Balance_{start:%Y%m%d}_{end:%Y%m%d}.pdf", PDF_TYPE)


# ---------- Excel -----------------------------------------------------------

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def bs_xlsx(request):
    _, end = _period(request)
    bs = ifrs.build_balance_sheet(COMPANY, end)
    return _send(xl_exporter.balance_sheet_xlsx(bs, _currency(request)),
                 f"Balance_Sheet_{end:%Y%m%d}.xlsx", XLSX_TYPE)


@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def pl_xlsx(request):
    start, end = _period(request)
    pl = ifrs.build_income_statement(COMPANY, start, end)
    return _send(xl_exporter.income_statement_xlsx(pl, _currency(request)),
                 f"Profit_Loss_{start:%Y%m%d}_{end:%Y%m%d}.xlsx", XLSX_TYPE)


@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def cf_xlsx(request):
    start, end = _period(request)
    cf = ifrs.build_cash_flow(COMPANY, start, end)
    return _send(xl_exporter.cash_flow_xlsx(cf, _currency(request)),
                 f"Cash_Flow_{start:%Y%m%d}_{end:%Y%m%d}.xlsx", XLSX_TYPE)


@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def tb_xlsx(request):
    start, end = _period(request)
    tb = ifrs.build_trial_balance(COMPANY, start, end)
    return _send(xl_exporter.trial_balance_xlsx(tb, _currency(request)),
                 f"Trial_Balance_{start:%Y%m%d}_{end:%Y%m%d}.xlsx", XLSX_TYPE)
