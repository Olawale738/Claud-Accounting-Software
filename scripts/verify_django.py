"""Verify Django can load the project + all new URLs resolve.

Sets DATABASE to in-memory SQLite so no Postgres is needed for the check.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Force in-memory SQLite before settings is loaded
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "finweb.settings")
os.environ["DJANGO_SECRET_KEY"] = "test-secret"

# Override the DB engine before settings imports
import django  # noqa: E402
from django.conf import settings as _s  # noqa: E402

# We need to import settings module, then patch DATABASES before django.setup()
import importlib
mod = importlib.import_module("finweb.settings")
mod.DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}

django.setup()

print("Django setup OK, version:", django.get_version())

# Import all reworked modules
from finreports import views_crm, views_esg, views_ai, views_exports  # noqa: E402
from finreports.services import db as db_svc, fx, ifrs, esg, ai  # noqa: E402
from finreports.exporters import pdf as pdf_exp, excel as xl_exp  # noqa: E402
from finreports import models_extension  # noqa: E402
print("All reworked modules import cleanly")

# Resolve every new URL
from django.urls import reverse  # noqa: E402

new_routes = [
    "esg_dashboard", "esg_data_entry", "esg_pdf", "esg_excel", "esg_ai_narrative", "esg_snapshot",
    "crm_dashboard", "crm_leads", "crm_lead_create", "crm_opportunities", "crm_opportunity_create",
    "ai_home", "ai_send", "ai_journal", "ai_anomaly", "ai_pl_narrative",
    "export_bs_pdf", "export_pl_pdf", "export_cf_pdf", "export_tb_pdf",
    "export_bs_xlsx", "export_pl_xlsx", "export_cf_xlsx", "export_tb_xlsx",
]
fail = 0
for name in new_routes:
    try:
        url = reverse(name)
        print(f"  OK  {name:30s} -> {url}")
    except Exception as e:  # noqa: BLE001
        print(f"  FAIL {name:30s} {e}")
        fail += 1

if fail:
    print(f"\n{fail} routes failed to resolve")
    raise SystemExit(1)
print("\nAll URLs resolve cleanly. Rework is wired in.")
