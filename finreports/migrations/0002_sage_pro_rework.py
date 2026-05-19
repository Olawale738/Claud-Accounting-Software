"""Sage Pro rework — CRM, ESG, AI conversation tables (all Django-managed)."""
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("finreports", "0001_initial"),
    ]

    operations = [
        # ---------------- CRM ----------------
        migrations.CreateModel(
            name="Lead",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True)),
                ("company_code", models.CharField(default="US001", max_length=5, db_index=True)),
                ("full_name", models.CharField(max_length=120)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("phone", models.CharField(blank=True, max_length=30)),
                ("company_name", models.CharField(blank=True, max_length=120)),
                ("title", models.CharField(blank=True, max_length=80)),
                ("source", models.CharField(default="other", max_length=20,
                    choices=[("website", "Website"), ("referral", "Referral"), ("event", "Event"),
                             ("cold_email", "Cold email"), ("ad", "Advertising"), ("other", "Other")])),
                ("status", models.CharField(default="new", max_length=20,
                    choices=[("new", "New"), ("contacted", "Contacted"), ("qualified", "Qualified"),
                             ("unqualified", "Unqualified"), ("converted", "Converted")])),
                ("estimated_value", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("currency", models.CharField(default="USD", max_length=3)),
                ("notes", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("owner", models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="owned_leads", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="Opportunity",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True)),
                ("company_code", models.CharField(default="US001", max_length=5, db_index=True)),
                ("name", models.CharField(max_length=160)),
                ("customer_id", models.CharField(blank=True, max_length=6)),
                ("stage", models.CharField(default="discovery", max_length=20,
                    choices=[("discovery", "Discovery"), ("proposal", "Proposal sent"),
                             ("negotiation", "Negotiation"), ("won", "Closed-won"), ("lost", "Closed-lost")])),
                ("amount", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("currency", models.CharField(default="USD", max_length=3)),
                ("probability", models.IntegerField(default=50)),
                ("expected_close", models.DateField(blank=True, null=True)),
                ("notes", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("lead", models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="opportunities", to="finreports.lead")),
                ("owner", models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="owned_opportunities", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="Activity",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True)),
                ("company_code", models.CharField(default="US001", max_length=5, db_index=True)),
                ("kind", models.CharField(default="note", max_length=20,
                    choices=[("call", "Call"), ("email", "Email"), ("meeting", "Meeting"),
                             ("note", "Note"), ("task", "Task")])),
                ("subject", models.CharField(max_length=200)),
                ("body", models.TextField(blank=True)),
                ("due_date", models.DateTimeField(blank=True, null=True)),
                ("completed", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("lead", models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="activities", to="finreports.lead")),
                ("opportunity", models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="activities", to="finreports.opportunity")),
                ("owner", models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="owned_activities", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),

        # ---------------- ESG ----------------
        migrations.CreateModel(
            name="ESGFramework",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True)),
                ("code", models.CharField(max_length=20, unique=True)),
                ("name", models.CharField(max_length=120)),
                ("version", models.CharField(blank=True, max_length=20)),
            ],
        ),
        migrations.CreateModel(
            name="ESGDataPoint",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True)),
                ("company_code", models.CharField(default="US001", max_length=5, db_index=True)),
                ("framework", models.CharField(default="GRI", max_length=20)),
                ("disclosure_code", models.CharField(max_length=30, db_index=True)),
                ("title", models.CharField(max_length=200)),
                ("pillar", models.CharField(default="Environmental", max_length=20,
                    choices=[("Environmental", "Environmental"), ("Social", "Social"),
                             ("Governance", "Governance"), ("Economic", "Economic")])),
                ("unit", models.CharField(blank=True, max_length=20)),
                ("year", models.IntegerField(db_index=True)),
                ("value", models.DecimalField(blank=True, decimal_places=4, max_digits=20, null=True)),
                ("narrative", models.TextField(blank=True)),
                ("evidence_url", models.URLField(blank=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["-year", "disclosure_code"],
                "unique_together": {("company_code", "disclosure_code", "year")},
            },
        ),
        migrations.CreateModel(
            name="ESGReportSnapshot",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True)),
                ("company_code", models.CharField(default="US001", max_length=5, db_index=True)),
                ("period_start", models.DateField()),
                ("period_end", models.DateField()),
                ("score", models.JSONField(default=dict)),
                ("summary", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("created_by", models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),

        # ---------------- AI ----------------
        migrations.CreateModel(
            name="AIConversation",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True)),
                ("title", models.CharField(default="New chat", max_length=200)),
                ("company_code", models.CharField(default="US001", max_length=5, db_index=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                    related_name="ai_conversations", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-updated_at"]},
        ),
        migrations.CreateModel(
            name="AIMessage",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True)),
                ("role", models.CharField(max_length=10,
                    choices=[("user", "user"), ("assistant", "assistant"), ("system", "system")])),
                ("content", models.TextField()),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("conversation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                    related_name="messages", to="finreports.aiconversation")),
            ],
            options={"ordering": ["created_at"]},
        ),
    ]
