"""AI assistant views — chat, journal suggestion, anomaly detection, narrative."""
from __future__ import annotations

import json
from datetime import date

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from finreports.decorators import ROLE_ADMIN, ROLE_MANAGER, require_roles, get_user_role
from finreports.models_extension import AIConversation, AIMessage
from finreports.services import ai, db, ifrs

COMPANY = "US001"


def _ctx(request) -> dict:
    role = get_user_role(request.user)
    return {
        "app_name": "Sage Pro — IFRS Accounting & ESG",
        "current_user": request.user,
        "user_role": role,
        "is_admin": role == ROLE_ADMIN,
        "is_manager": role == ROLE_MANAGER,
    }


# ---------- Chat ------------------------------------------------------------

@login_required(login_url="/finreports/login/")
def ai_chat_home(request):
    ctx = _ctx(request)
    ctx["conversations"] = AIConversation.objects.filter(user=request.user).order_by("-updated_at")[:50]
    return render(request, "finreports/ai/chat.html", ctx)


@login_required(login_url="/finreports/login/")
def ai_chat_thread(request, conversation_id: int):
    ctx = _ctx(request)
    conv = get_object_or_404(AIConversation, id=conversation_id, user=request.user)
    ctx["conversation"] = conv
    ctx["messages"] = conv.messages.all()
    ctx["conversations"] = AIConversation.objects.filter(user=request.user).order_by("-updated_at")[:50]
    return render(request, "finreports/ai/chat.html", ctx)


@login_required(login_url="/finreports/login/")
@require_POST
def ai_chat_send(request):
    """POST: {conversation_id?, message}  ->  JSON {ok, conversation_id, reply}"""
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except Exception:
        payload = {}
    user_msg = (payload.get("message") or "").strip()
    if not user_msg:
        return JsonResponse({"ok": False, "error": "Empty message"}, status=400)

    conv_id = payload.get("conversation_id")
    if conv_id:
        conv = get_object_or_404(AIConversation, id=int(conv_id), user=request.user)
    else:
        conv = AIConversation.objects.create(
            user=request.user, company_code=COMPANY,
            title=user_msg[:60] or "New chat",
        )

    AIMessage.objects.create(conversation=conv, role="user", content=user_msg)

    history = [
        {"role": m.role, "content": m.content}
        for m in conv.messages.order_by("created_at")[:30]
        if m.role in ("user", "assistant")
    ]
    if history and history[-1]["role"] == "user":
        # The just-saved user message is already in history; strip it for the API call
        history = history[:-1]
    result = ai.chat(history, user_msg)
    reply = result.get("text") or result.get("error", "")
    AIMessage.objects.create(conversation=conv, role="assistant", content=reply)
    conv.save(update_fields=["updated_at"])
    return JsonResponse({
        "ok": result.get("ok", False),
        "conversation_id": conv.id,
        "reply": reply,
        "error": result.get("error", ""),
    })


# ---------- Journal-entry suggester ----------------------------------------

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def ai_journal_suggest(request):
    ctx = _ctx(request)
    if request.method == "POST":
        desc = request.POST.get("description", "").strip()
        currency = request.POST.get("currency", "USD")
        result = ai.suggest_journal_entry(desc, currency=currency)
        ctx.update({"description": desc, "result": result, "lines": result.get("lines", [])})
    return render(request, "finreports/ai/journal_suggest.html", ctx)


# ---------- Anomaly detection ----------------------------------------------

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def ai_anomaly_scan(request):
    """Pull the latest N journal lines from the legacy schema and ask Claude to flag anomalies."""
    ctx = _ctx(request)
    sample_size = int(request.GET.get("n", 100))
    rows = db.query(
        """
        SELECT je.je_id, jei.transaction_date, jei.description,
               jei.general_ledger_number, jei.debit_credit, jei.amount
        FROM journal_entry_item jei
        JOIN journal_entry je
          ON je.company_code=jei.company_code AND je.je_id=jei.je_id
        WHERE jei.company_code=%s
        ORDER BY jei.transaction_date DESC
        LIMIT %s
        """,
        (COMPANY, sample_size),
    )
    txns = []
    for r in rows:
        txns.append({
            "je_id": r[0], "date": str(r[1]) if r[1] else "",
            "description": r[2] or "",
            "account": r[3], "dr_cr": r[4],
            "amount": float(r[5]) if r[5] is not None else 0.0,
        })
    result = ai.detect_anomalies(txns) if txns else {"ok": False, "error": "No journal lines found", "flagged": []}
    ctx["transactions"] = txns
    ctx["result"] = result
    return render(request, "finreports/ai/anomaly_scan.html", ctx)


# ---------- IFRS narrative (P&L) -------------------------------------------

@require_roles(ROLE_ADMIN, ROLE_MANAGER)
def ai_pl_narrative(request):
    """Auto-write a Director's commentary for the current P&L."""
    today = date.today()
    period_start = date(today.year, 1, 1)
    pl = ifrs.build_income_statement(COMPANY, period_start, today)
    payload = {
        "revenue": pl.total_revenue,
        "gross_profit": pl.gross_profit,
        "operating_profit": pl.operating_profit,
        "profit_before_tax": pl.profit_before_tax,
        "profit_for_period": pl.profit_for_period,
        "period": [str(period_start), str(today)],
    }
    result = ai.narrative_for_report(payload, kind="ifrs")
    return JsonResponse(result)
