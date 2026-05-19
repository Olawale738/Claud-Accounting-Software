"""
Sage Pro extension models — Django-managed (the legacy `models.py` is `managed=False`).

These tables are created and owned by Django and live alongside the legacy
ocean_stream schema. They power the new CRM, ESG data capture, and AI
conversation history features.

Run:
    python manage.py makemigrations finreports
    python manage.py migrate
"""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone


# ============================================================================
#  CRM
# ============================================================================

class Lead(models.Model):
    """Top-of-funnel CRM record — not yet a customer."""
    STATUS_CHOICES = [
        ("new", "New"),
        ("contacted", "Contacted"),
        ("qualified", "Qualified"),
        ("unqualified", "Unqualified"),
        ("converted", "Converted"),
    ]
    SOURCE_CHOICES = [
        ("website", "Website"),
        ("referral", "Referral"),
        ("event", "Event"),
        ("cold_email", "Cold email"),
        ("ad", "Advertising"),
        ("other", "Other"),
    ]
    company_code = models.CharField(max_length=5, default="US001", db_index=True)
    full_name    = models.CharField(max_length=120)
    email        = models.EmailField(blank=True)
    phone        = models.CharField(max_length=30, blank=True)
    company_name = models.CharField(max_length=120, blank=True)
    title        = models.CharField(max_length=80, blank=True)
    source       = models.CharField(max_length=20, choices=SOURCE_CHOICES, default="other")
    status       = models.CharField(max_length=20, choices=STATUS_CHOICES, default="new")
    estimated_value = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency     = models.CharField(max_length=3, default="USD")
    owner        = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name="owned_leads")
    notes        = models.TextField(blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status"]), models.Index(fields=["company_code"])]

    def __str__(self) -> str:  # pragma: no cover
        return f"{self.full_name} ({self.company_name})"


class Opportunity(models.Model):
    """Sales opportunity — a qualified lead becoming a deal."""
    STAGE_CHOICES = [
        ("discovery",  "Discovery"),
        ("proposal",   "Proposal sent"),
        ("negotiation","Negotiation"),
        ("won",        "Closed-won"),
        ("lost",       "Closed-lost"),
    ]
    company_code   = models.CharField(max_length=5, default="US001", db_index=True)
    name           = models.CharField(max_length=160)
    customer_id    = models.CharField(max_length=6, blank=True,
                                      help_text="Optional link to legacy customer_names.customer_id")
    lead           = models.ForeignKey(Lead, on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name="opportunities")
    stage          = models.CharField(max_length=20, choices=STAGE_CHOICES, default="discovery")
    amount         = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency       = models.CharField(max_length=3, default="USD")
    probability    = models.IntegerField(default=50, help_text="Percent 0-100")
    expected_close = models.DateField(null=True, blank=True)
    owner          = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                       on_delete=models.SET_NULL, related_name="owned_opportunities")
    notes          = models.TextField(blank=True)
    created_at     = models.DateTimeField(auto_now_add=True)
    updated_at     = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["stage"]), models.Index(fields=["company_code"])]

    @property
    def weighted_amount(self) -> float:
        try:
            return float(self.amount) * (self.probability / 100.0)
        except Exception:
            return 0.0

    def __str__(self) -> str:  # pragma: no cover
        return f"{self.name} [{self.stage}]"


class Activity(models.Model):
    """Calls / emails / meetings / tasks logged against a lead or opportunity."""
    KIND_CHOICES = [
        ("call",    "Call"),
        ("email",   "Email"),
        ("meeting", "Meeting"),
        ("note",    "Note"),
        ("task",    "Task"),
    ]
    company_code = models.CharField(max_length=5, default="US001", db_index=True)
    kind         = models.CharField(max_length=20, choices=KIND_CHOICES, default="note")
    subject      = models.CharField(max_length=200)
    body         = models.TextField(blank=True)
    lead         = models.ForeignKey(Lead, on_delete=models.CASCADE, null=True, blank=True,
                                     related_name="activities")
    opportunity  = models.ForeignKey(Opportunity, on_delete=models.CASCADE, null=True, blank=True,
                                     related_name="activities")
    due_date     = models.DateTimeField(null=True, blank=True)
    completed    = models.BooleanField(default=False)
    owner        = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name="owned_activities")
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:  # pragma: no cover
        return f"{self.get_kind_display()}: {self.subject}"


# ============================================================================
#  ESG
# ============================================================================

class ESGFramework(models.Model):
    """Lookup of supported sustainability frameworks (GRI, IFRS S1, IFRS S2, SASB...)."""
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=120)
    version = models.CharField(max_length=20, blank=True)

    def __str__(self) -> str:  # pragma: no cover
        return f"{self.code} — {self.name}"


class ESGDataPoint(models.Model):
    """A single ESG disclosure value, identified by framework + disclosure_code + year."""
    PILLAR_CHOICES = [
        ("Environmental", "Environmental"),
        ("Social",        "Social"),
        ("Governance",    "Governance"),
        ("Economic",      "Economic"),
    ]
    company_code     = models.CharField(max_length=5, default="US001", db_index=True)
    framework        = models.CharField(max_length=20, default="GRI",
                                         help_text="GRI / IFRS S1 / IFRS S2 / SASB")
    disclosure_code  = models.CharField(max_length=30, db_index=True)
    title            = models.CharField(max_length=200)
    pillar           = models.CharField(max_length=20, choices=PILLAR_CHOICES, default="Environmental")
    unit             = models.CharField(max_length=20, blank=True)
    year             = models.IntegerField(db_index=True)
    value            = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)
    narrative        = models.TextField(blank=True)
    evidence_url     = models.URLField(blank=True)
    updated_at       = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("company_code", "disclosure_code", "year")]
        ordering = ["-year", "disclosure_code"]

    def __str__(self) -> str:  # pragma: no cover
        return f"{self.disclosure_code} {self.year}: {self.value} {self.unit}"


class ESGReportSnapshot(models.Model):
    """A persisted ESG report run — useful for audit trail."""
    company_code = models.CharField(max_length=5, default="US001", db_index=True)
    period_start = models.DateField()
    period_end   = models.DateField()
    score        = models.JSONField(default=dict)
    summary      = models.TextField(blank=True)
    created_by   = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL)
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


# ============================================================================
#  AI assistant
# ============================================================================

class AIConversation(models.Model):
    """A persisted chat thread with the Sage Pro AI assistant."""
    user        = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                    related_name="ai_conversations")
    title       = models.CharField(max_length=200, default="New chat")
    company_code = models.CharField(max_length=5, default="US001", db_index=True)
    created_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:  # pragma: no cover
        return self.title


class AIMessage(models.Model):
    ROLE_CHOICES = [("user", "user"), ("assistant", "assistant"), ("system", "system")]
    conversation = models.ForeignKey(AIConversation, on_delete=models.CASCADE,
                                     related_name="messages")
    role        = models.CharField(max_length=10, choices=ROLE_CHOICES)
    content     = models.TextField()
    created_at  = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["created_at"]
