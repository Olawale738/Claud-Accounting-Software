"""CRM views — Leads, Opportunities, Activities. Wired into the existing decorators."""
from __future__ import annotations

from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum, Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from finreports.decorators import ROLE_ADMIN, ROLE_MANAGER, ROLE_WORKER, require_roles, get_user_role
from finreports.models_extension import Activity, Lead, Opportunity

COMPANY = "US001"


def _ctx(request) -> dict:
    role = get_user_role(request.user)
    return {
        "app_name": "Sage Pro — IFRS Accounting & ESG",
        "current_user": request.user,
        "user_role": role,
        "is_admin": role == ROLE_ADMIN,
        "is_manager": role == ROLE_MANAGER,
        "is_worker": role == ROLE_WORKER,
        "active_currency": request.COOKIES.get("aetheryon_currency", "NGN"),
    }


# ---------- CRM Dashboard ---------------------------------------------------

@login_required(login_url="/finreports/login/")
def crm_dashboard(request):
    ctx = _ctx(request)
    leads_qs = Lead.objects.filter(company_code=COMPANY)
    opps_qs  = Opportunity.objects.filter(company_code=COMPANY)
    ctx.update({
        "lead_count":      leads_qs.count(),
        "new_leads":       leads_qs.filter(status="new").count(),
        "qualified_leads": leads_qs.filter(status="qualified").count(),
        "pipeline_total":  opps_qs.exclude(stage__in=["won", "lost"]).aggregate(t=Sum("amount"))["t"] or 0,
        "weighted_pipeline": sum((o.weighted_amount for o in opps_qs.exclude(stage__in=["won", "lost"])), 0.0),
        "won_total":       opps_qs.filter(stage="won").aggregate(t=Sum("amount"))["t"] or 0,
        "lost_total":      opps_qs.filter(stage="lost").aggregate(t=Sum("amount"))["t"] or 0,
        "by_stage":        list(opps_qs.values("stage").annotate(c=Count("id"), v=Sum("amount"))),
        "recent_leads":    leads_qs.order_by("-created_at")[:10],
        "recent_activity": Activity.objects.filter(company_code=COMPANY).order_by("-created_at")[:10],
    })
    return render(request, "finreports/crm/dashboard.html", ctx)


# ---------- Leads -----------------------------------------------------------

@login_required(login_url="/finreports/login/")
def lead_list(request):
    ctx = _ctx(request)
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    qs = Lead.objects.filter(company_code=COMPANY)
    if q:
        qs = qs.filter(
            Q(full_name__icontains=q) | Q(company_name__icontains=q) | Q(email__icontains=q)
        )
    if status:
        qs = qs.filter(status=status)
    ctx["leads"] = qs.order_by("-created_at")
    ctx["q"] = q
    ctx["status"] = status
    ctx["status_choices"] = Lead.STATUS_CHOICES
    return render(request, "finreports/crm/lead_list.html", ctx)


@require_roles(ROLE_ADMIN, ROLE_MANAGER, ROLE_WORKER)
def lead_create(request):
    ctx = _ctx(request)
    if request.method == "POST":
        Lead.objects.create(
            company_code=COMPANY,
            full_name=request.POST.get("full_name", "").strip(),
            email=request.POST.get("email", "").strip(),
            phone=request.POST.get("phone", "").strip(),
            company_name=request.POST.get("company_name", "").strip(),
            title=request.POST.get("title", "").strip(),
            source=request.POST.get("source", "other"),
            status=request.POST.get("status", "new"),
            estimated_value=request.POST.get("estimated_value") or 0,
            currency=request.POST.get("currency", "USD"),
            owner=request.user if request.user.is_authenticated else None,
            notes=request.POST.get("notes", ""),
        )
        messages.success(request, "Lead created.")
        return redirect("/finreports/crm/leads/")
    ctx["status_choices"] = Lead.STATUS_CHOICES
    ctx["source_choices"] = Lead.SOURCE_CHOICES
    return render(request, "finreports/crm/lead_form.html", ctx)


@login_required(login_url="/finreports/login/")
def lead_detail(request, lead_id: int):
    ctx = _ctx(request)
    lead = get_object_or_404(Lead, id=lead_id, company_code=COMPANY)
    if request.method == "POST" and request.POST.get("_action") == "convert":
        opp = Opportunity.objects.create(
            company_code=COMPANY,
            name=f"{lead.company_name or lead.full_name} — Opportunity",
            lead=lead, amount=lead.estimated_value, currency=lead.currency,
            owner=lead.owner or request.user,
        )
        lead.status = "converted"
        lead.save(update_fields=["status"])
        messages.success(request, "Lead converted to opportunity.")
        return redirect(f"/finreports/crm/opportunities/{opp.id}/")
    ctx["lead"] = lead
    ctx["activities"] = lead.activities.order_by("-created_at")
    return render(request, "finreports/crm/lead_detail.html", ctx)


# ---------- Opportunities ---------------------------------------------------

@login_required(login_url="/finreports/login/")
def opportunity_list(request):
    ctx = _ctx(request)
    stage = request.GET.get("stage", "")
    qs = Opportunity.objects.filter(company_code=COMPANY)
    if stage:
        qs = qs.filter(stage=stage)
    ctx["opportunities"] = qs.order_by("-created_at")
    ctx["stage_choices"] = Opportunity.STAGE_CHOICES
    ctx["stage"] = stage
    return render(request, "finreports/crm/opportunity_list.html", ctx)


@require_roles(ROLE_ADMIN, ROLE_MANAGER, ROLE_WORKER)
def opportunity_create(request):
    ctx = _ctx(request)
    if request.method == "POST":
        Opportunity.objects.create(
            company_code=COMPANY,
            name=request.POST.get("name", "").strip(),
            customer_id=request.POST.get("customer_id", ""),
            stage=request.POST.get("stage", "discovery"),
            amount=request.POST.get("amount") or 0,
            currency=request.POST.get("currency", "USD"),
            probability=int(request.POST.get("probability") or 50),
            owner=request.user if request.user.is_authenticated else None,
            notes=request.POST.get("notes", ""),
        )
        messages.success(request, "Opportunity created.")
        return redirect("/finreports/crm/opportunities/")
    ctx["stage_choices"] = Opportunity.STAGE_CHOICES
    return render(request, "finreports/crm/opportunity_form.html", ctx)


@login_required(login_url="/finreports/login/")
def opportunity_detail(request, opportunity_id: int):
    ctx = _ctx(request)
    opp = get_object_or_404(Opportunity, id=opportunity_id, company_code=COMPANY)
    if request.method == "POST":
        opp.stage = request.POST.get("stage", opp.stage)
        opp.probability = int(request.POST.get("probability") or opp.probability)
        opp.save(update_fields=["stage", "probability", "updated_at"])
        messages.success(request, "Opportunity updated.")
        return redirect(f"/finreports/crm/opportunities/{opp.id}/")
    ctx["opportunity"] = opp
    ctx["stage_choices"] = Opportunity.STAGE_CHOICES
    ctx["activities"] = opp.activities.order_by("-created_at")
    return render(request, "finreports/crm/opportunity_detail.html", ctx)


# ---------- Activities ------------------------------------------------------

@require_roles(ROLE_ADMIN, ROLE_MANAGER, ROLE_WORKER)
def activity_create(request):
    if request.method == "POST":
        Activity.objects.create(
            company_code=COMPANY,
            kind=request.POST.get("kind", "note"),
            subject=request.POST.get("subject", "").strip()[:200],
            body=request.POST.get("body", ""),
            lead_id=request.POST.get("lead_id") or None,
            opportunity_id=request.POST.get("opportunity_id") or None,
            owner=request.user if request.user.is_authenticated else None,
        )
        messages.success(request, "Activity logged.")
    return redirect(request.META.get("HTTP_REFERER", "/finreports/crm/"))
