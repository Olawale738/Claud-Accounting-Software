"""ESG v2 — structured Sustainability dashboard + PDF/Excel exports."""
from __future__ import annotations

from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render

from finreports.decorators import ROLE_ADMIN, ROLE_MANAGER, require_roles, get_user_role
from finreports.exporters.pdf import esg_report_pdf
from finreports.exporters.excel import esg_report_xlsx
from finreports.models_extension import ESGDataPoint, ESGReportSnapshot
from finreports.services import ai, esg as esg_service

COMPANY = "US001"


def _ctx(request) -> dict:
    role = get_user_role(request.user)
    return {
        "app_name": "Sage Pro — IFRS Accounting & ESG",
        "current_user": request.user,
        "user_role": role,
        "is_admin": role == ROLE_ADMIN,
        "is_manager": role == ROLE_MANAGER,
        "active_currency": request.COOKIES.get("aetheryon_currency", "NGN"),
    }


def _period(request) -> tuple[date, date]:
    year = int(request.GET.get("year") or date.today().year)
    return date(year, 1, 1), date(year, 12, 31)


# ---------- Dashboard -------------------------------------------------------

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def esg_dashboard(request):
    ctx = _ctx(request)
    start, end = _period(request)
    report = esg_service.build_esg_report(COMPANY, start, end)
    ctx["report"] = report
    ctx["year"] = end.year
    ctx["frameworks"] = sorted({d.framework for d in report.disclosures})
    ctx["pillars"] = ["Environmental", "Social", "Governance", "Economic"]
    return render(request, "finreports/esg/dashboard.html", ctx)


# ---------- Data-point capture form ----------------------------------------

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def esg_data_entry(request):
    ctx = _ctx(request)
    if request.method == "POST":
        ESGDataPoint.objects.update_or_create(
            company_code=COMPANY,
            disclosure_code=request.POST.get("disclosure_code", "").strip(),
            year=int(request.POST.get("year", date.today().year)),
            defaults={
                "framework": request.POST.get("framework", "GRI"),
                "title": request.POST.get("title", "").strip()[:200],
                "pillar": request.POST.get("pillar", "Environmental"),
                "unit": request.POST.get("unit", "").strip(),
                "value": request.POST.get("value") or None,
                "narrative": request.POST.get("narrative", ""),
                "evidence_url": request.POST.get("evidence_url", "").strip(),
            },
        )
        messages.success(request, "ESG data point saved.")
        return redirect("/finreports/esg/")
    return render(request, "finreports/esg/data_entry.html", ctx)


# ---------- Exports ---------------------------------------------------------

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def esg_pdf(request):
    start, end = _period(request)
    report = esg_service.build_esg_report(COMPANY, start, end)
    buf = esg_report_pdf(report)
    resp = HttpResponse(buf.getvalue(), content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="ESG_Report_{end.year}.pdf"'
    return resp


@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def esg_excel(request):
    start, end = _period(request)
    report = esg_service.build_esg_report(COMPANY, start, end)
    buf = esg_report_xlsx(report)
    resp = HttpResponse(
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = f'attachment; filename="ESG_Report_{end.year}.xlsx"'
    return resp


# ---------- AI-assisted narrative ------------------------------------------

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def esg_ai_narrative(request):
    """Generate a polished sustainability narrative with Claude."""
    start, end = _period(request)
    report = esg_service.build_esg_report(COMPANY, start, end)
    payload = {
        "company_code": report.company_code,
        "period": [str(start), str(end)],
        "score": report.score,
        "disclosures": [
            {"code": d.code, "framework": d.framework, "title": d.title,
             "pillar": d.pillar, "value": d.value, "unit": d.unit}
            for d in report.disclosures
        ],
        "materiality": report.materiality_topics,
    }
    result = ai.narrative_for_report(payload, kind="esg")
    return JsonResponse(result)


@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def esg_snapshot(request):
    start, end = _period(request)
    report = esg_service.build_esg_report(COMPANY, start, end)
    snap = ESGReportSnapshot.objects.create(
        company_code=COMPANY,
        period_start=start,
        period_end=end,
        score=report.score,
        summary=report.narrative.get("scope", ""),
        created_by=request.user if request.user.is_authenticated else None,
    )
    messages.success(request, f"ESG snapshot #{snap.id} saved for {end.year}.")
    return redirect("/finreports/esg/")
