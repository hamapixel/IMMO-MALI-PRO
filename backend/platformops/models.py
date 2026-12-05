from django.conf import settings
from django.db import models
from .entitlements import default_modules

class Dossier(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "À compléter"
        SUBMITTED = "submitted", "À vérifier"
        APPROVED = "approved", "Vérifié"
        REJECTED = "rejected", "À corriger"
    organization = models.OneToOneField("organizations.Organization", on_delete=models.PROTECT, related_name="verification")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    address = models.CharField(max_length=250, blank=True)
    reference = models.CharField(max_length=120, blank=True)
    reason = models.CharField(max_length=500, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

class Evidence(models.Model):
    dossier = models.ForeignKey(Dossier, on_delete=models.PROTECT, related_name="documents")
    label = models.CharField(max_length=100)
    data = models.BinaryField(editable=False)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

class PlatformAudit(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=80)
    target = models.CharField(max_length=100)
    details = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-created_at", "-pk"]

class Plan(models.Model):
    name = models.CharField(max_length=80, unique=True)
    monthly_xof = models.PositiveIntegerField()
    annual_xof = models.PositiveIntegerField(null=True, blank=True)
    pricing_kind = models.CharField(max_length=8, choices=[('free','Gratuit'),('paid','Payant'),('quote','Sur devis')], default='paid')
    published = models.BooleanField(default=False)
    trial_days = models.PositiveSmallIntegerField(default=0)
    modules = models.JSONField(default=default_modules)
    max_agencies = models.PositiveIntegerField(null=True, blank=True)
    max_agents = models.PositiveIntegerField(null=True, blank=True)
    max_properties = models.PositiveIntegerField(null=True, blank=True)
    max_listings = models.PositiveIntegerField(null=True, blank=True)
    max_roles = models.PositiveIntegerField(null=True, blank=True)
    max_parcels = models.PositiveIntegerField(null=True, blank=True)
    max_lots = models.PositiveIntegerField(null=True, blank=True)
    max_clients = models.PositiveIntegerField(null=True, blank=True)
    max_contracts = models.PositiveIntegerField(null=True, blank=True)
    max_templates = models.PositiveIntegerField(null=True, blank=True)
    max_documents = models.PositiveIntegerField(null=True, blank=True)
    max_leases = models.PositiveIntegerField(null=True, blank=True)
    max_social_housing = models.PositiveIntegerField(null=True, blank=True)
    max_rent_to_own = models.PositiveIntegerField(null=True, blank=True)
    active = models.BooleanField(default=True)

class Subscription(models.Model):
    organization = models.OneToOneField("organizations.Organization", on_delete=models.PROTECT, related_name="platform_subscription")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT)
    billing = models.CharField(max_length=7, choices=[("monthly", "Mensuel"), ("annual", "Annuel")], blank=True, default="")
    # Null denotes a pre-policy subscription; [] is an administrative grant.
    paid_periods = models.JSONField(null=True, blank=True, default=None)
    starts_on = models.DateField()
    ends_on = models.DateField()
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(ends_on__gte=models.F("starts_on")), name="subscription_valid_dates")]
