"""End-to-end test using SQLite + Django test client."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ["DJANGO_SETTINGS_MODULE"] = "finweb.settings"
os.environ["DJANGO_SECRET_KEY"] = "test-secret-for-e2e"

import importlib
mod = importlib.import_module("finweb.settings")
mod.DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
mod.ALLOWED_HOSTS = ["*"]

import django
django.setup()

from django.core.management import call_command
from django.test import Client
from django.contrib.auth.models import User, Group

print("Applying migrations to in-memory SQLite...")
call_command("migrate", "--run-syncdb", "--no-input", verbosity=0)
print("  migrations applied")

admin_grp, _ = Group.objects.get_or_create(name="Admin")
u = User.objects.create_user(username="ceo", password="x", is_superuser=True, is_staff=True)
u.groups.add(admin_grp)

client = Client()
assert client.login(username="ceo", password="x"), "login failed"
print("Logged in as ceo")

checks = [
    ("/finreports/crm/", "CRM dashboard"),
    ("/finreports/crm/leads/", "Lead list"),
    ("/finreports/crm/leads/new/", "New lead form"),
    ("/finreports/crm/opportunities/", "Opportunity list"),
    ("/finreports/crm/opportunities/new/", "New opportunity form"),
    ("/finreports/esg/", "ESG dashboard"),
    ("/finreports/esg/data/new/", "ESG data entry"),
    ("/finreports/ai/", "AI chat home"),
]
fail = 0
for url, label in checks:
    resp = client.get(url)
    status = "OK" if resp.status_code == 200 else "FAIL"
    print(f"  {status} [{resp.status_code}] {url:40s} {label}")
    if resp.status_code != 200:
        fail += 1

resp = client.post("/finreports/crm/leads/new/", {
    "full_name": "Jane Acme", "email": "jane@acme.test",
    "company_name": "Acme Corp", "source": "referral", "status": "new",
    "estimated_value": "12500", "currency": "USD", "notes": "Test lead",
}, follow=True)
print(f"  POST lead create -> {resp.status_code}")

from finreports.models_extension import Lead, Opportunity, ESGDataPoint
print(f"  Leads in DB: {Lead.objects.count()}")

resp = client.post("/finreports/esg/data/new/", {
    "disclosure_code": "GRI 305-1", "framework": "GRI", "year": "2025",
    "title": "Scope 1 emissions", "pillar": "Environmental", "unit": "tCO2e",
    "value": "1450.5", "narrative": "Fleet + office heating",
}, follow=True)
print(f"  POST ESG data point -> {resp.status_code}")
print(f"  ESG data points in DB: {ESGDataPoint.objects.count()}")

resp = client.get("/finreports/esg/pdf/?year=2025")
ct = resp.get("Content-Type", "")
is_pdf = resp.status_code == 200 and resp.content[:4] == b"%PDF"
print(f"  GET ESG PDF: {resp.status_code}, {len(resp.content)} bytes, {ct}, valid={is_pdf}")
if not is_pdf:
    fail += 1

resp = client.get("/finreports/esg/excel/?year=2025")
is_xlsx = resp.status_code == 200 and resp.content[:2] == b"PK"
print(f"  GET ESG Excel: {resp.status_code}, {len(resp.content)} bytes, valid={is_xlsx}")
if not is_xlsx:
    fail += 1

# CRM lead detail
lead = Lead.objects.first()
if lead:
    resp = client.get(f"/finreports/crm/leads/{lead.id}/")
    print(f"  GET lead detail #{lead.id}: {resp.status_code}")
    if resp.status_code != 200:
        fail += 1

if fail:
    print("\n" + str(fail) + " checks failed")
    sys.exit(1)
print("\nALL E2E CHECKS PASSED")
