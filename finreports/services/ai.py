"""
AI assistant powered by Anthropic Claude.

Capabilities exposed to the rest of the app:
    chat(messages)                       - generic conversation
    suggest_journal_entry(description)   - propose double-entry lines for a free-text txn
    detect_anomalies(transactions)       - flag suspicious entries in a list of journal lines
    narrative_for_report(report, kind)   - generate IFRS / ESG narrative text from a report dict

The Anthropic SDK is imported lazily and the module degrades gracefully when the
SDK is missing or no API key is configured — every public function still returns
a structured dict so callers don't blow up in production.
"""
from __future__ import annotations

import json
import os
from typing import Any, Optional

from django.conf import settings

SYSTEM_PROMPT_FINANCE = (
    "You are 'Sage Pro Assistant', a senior IFRS-trained accountant integrated into "
    "an accounting platform. Be precise, cite the relevant IFRS standard when "
    "appropriate (e.g. IFRS 15, IAS 1, IFRS 9), and prefer concise, professional "
    "answers. When suggesting journal entries, ALWAYS produce balanced double-entry "
    "lines and explain the rationale."
)

SYSTEM_PROMPT_ESG = (
    "You are 'Sage Pro Sustainability Assistant'. You help users produce ESG / "
    "sustainability disclosures aligned with GRI Standards 2021, IFRS S1 (General "
    "Requirements) and IFRS S2 (Climate-related Disclosures). Be balanced, avoid "
    "greenwashing, and ground claims in the data the user shares."
)


def _get_api_key() -> str:
    return (
        getattr(settings, "ANTHROPIC_API_KEY", None)
        or os.environ.get("ANTHROPIC_API_KEY", "")
    )


def _get_model() -> str:
    return (
        getattr(settings, "ANTHROPIC_MODEL", None)
        or os.environ.get("ANTHROPIC_MODEL")
        or "claude-sonnet-4-5"
    )


def _client():
    """Lazy-import the Anthropic SDK so the rest of the app works without it."""
    try:
        import anthropic  # noqa: WPS433
    except ImportError:
        return None
    key = _get_api_key()
    if not key:
        return None
    return anthropic.Anthropic(api_key=key)


def _call(messages: list[dict], system: str, max_tokens: int = 1024) -> dict:
    """Low-level Anthropic call. Returns a dict {ok, text, error}."""
    client = _client()
    if client is None:
        return {
            "ok": False,
            "text": "",
            "error": (
                "Anthropic SDK not installed or ANTHROPIC_API_KEY is missing. "
                "Set ANTHROPIC_API_KEY in your environment and `pip install anthropic`."
            ),
        }
    try:
        resp = client.messages.create(
            model=_get_model(),
            system=system,
            max_tokens=max_tokens,
            messages=messages,
        )
        parts = [b.text for b in resp.content if getattr(b, "type", "") == "text"]
        return {"ok": True, "text": "".join(parts).strip(), "error": ""}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "text": "", "error": str(e)}


# ---------- Public API ------------------------------------------------------

def chat(history: list[dict], user_message: str, system: Optional[str] = None) -> dict:
    """Generic chat. `history` is a list of {role: user|assistant, content: str}."""
    messages = list(history) + [{"role": "user", "content": user_message}]
    return _call(messages, system or SYSTEM_PROMPT_FINANCE)


def suggest_journal_entry(description: str, currency: str = "USD") -> dict:
    """Propose balanced double-entry journal lines for `description`.

    Returns {ok, text, lines: [{account, debit, credit, narrative}], explanation}.
    """
    prompt = (
        f"Propose journal entries to record the following transaction. Respond as STRICT JSON "
        f"with shape {{\"lines\":[{{\"account\":str,\"debit\":number,\"credit\":number,\"narrative\":str}}],"
        f"\"explanation\":str}}. Currency is {currency}. Ensure total debits equal total credits.\n\n"
        f"Transaction: {description}"
    )
    result = _call([{"role": "user", "content": prompt}], SYSTEM_PROMPT_FINANCE, max_tokens=800)
    if not result["ok"]:
        return result | {"lines": [], "explanation": ""}
    parsed = _safe_json(result["text"])
    return {
        "ok": True,
        "text": result["text"],
        "lines": parsed.get("lines", []) if isinstance(parsed, dict) else [],
        "explanation": parsed.get("explanation", "") if isinstance(parsed, dict) else "",
    }


def detect_anomalies(transactions: list[dict]) -> dict:
    """Given a list of journal lines, ask the model to flag anomalies.

    Each transaction must have at least: date, account, debit, credit, description.
    Returns {ok, flagged: [{idx, reason, severity}], summary}.
    """
    payload = json.dumps(transactions[:200], default=str)
    prompt = (
        "Review the following journal lines and identify anomalies (duplicate entries, "
        "round-number outliers, missing accounts, unbalanced pairs, weekend postings, "
        "amounts above industry tolerance). Respond as STRICT JSON: "
        "{\"flagged\":[{\"idx\":int,\"reason\":str,\"severity\":\"low|medium|high\"}],"
        "\"summary\":str}.\n\nJournal lines:\n" + payload
    )
    result = _call([{"role": "user", "content": prompt}], SYSTEM_PROMPT_FINANCE, max_tokens=1200)
    if not result["ok"]:
        return result | {"flagged": [], "summary": ""}
    parsed = _safe_json(result["text"])
    return {
        "ok": True,
        "text": result["text"],
        "flagged": parsed.get("flagged", []) if isinstance(parsed, dict) else [],
        "summary": parsed.get("summary", "") if isinstance(parsed, dict) else "",
    }


def narrative_for_report(report: dict, kind: str = "ifrs") -> dict:
    """Generate narrative text for an IFRS or ESG report. `report` is JSON-serialisable."""
    system = SYSTEM_PROMPT_ESG if kind.lower() == "esg" else SYSTEM_PROMPT_FINANCE
    body = json.dumps(report, default=str)[:8000]
    prompt = (
        f"Produce a polished {kind.upper()} narrative (350-500 words, professional tone, "
        f"no fabrication, ground every number in the data provided). Use Markdown headings. "
        f"Data:\n{body}"
    )
    return _call([{"role": "user", "content": prompt}], system, max_tokens=1800)


def _safe_json(text: str) -> Any:
    """Try to parse JSON; tolerate markdown ```json``` fences."""
    if not text:
        return {}
    s = text.strip()
    if s.startswith("```"):
        s = s.strip("`")
        if s.lower().startswith("json"):
            s = s[4:]
        s = s.strip()
    try:
        return json.loads(s)
    except Exception:
        # Try to find the first balanced JSON object
        start = s.find("{")
        if start == -1:
            return {}
        depth = 0
        for i in range(start, len(s)):
            if s[i] == "{":
                depth += 1
            elif s[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(s[start : i + 1])
                    except Exception:
                        return {}
        return {}
