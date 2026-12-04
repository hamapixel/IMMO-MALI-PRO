import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q

class PaymentIntent(models.Model):
    """An immutable payment quote, not an accounting entry."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT)
    payer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    purpose = models.CharField(max_length=16, choices=[("subscription","Abonnement"),("rent","Loyer")])
    beneficiary = models.CharField(max_length=16, choices=[("platform","BTDIGIT"),("organization","Organisation")])
    target = models.CharField(max_length=100)
    amount_xof = models.PositiveBigIntegerField()
    currency = models.CharField(max_length=3, default="XOF", editable=False)
    request_key = models.UUIDField()
    state = models.CharField(max_length=16, choices=[("draft","Préparé"),("cancelled","Annulé"),("expired","Expiré")], default="draft")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["payer","request_key"],name="payment_intent_idempotency"),
            models.UniqueConstraint(fields=["organization","purpose","target"],condition=Q(state="draft"),name="payment_one_draft_target"),
            models.CheckConstraint(condition=Q(amount_xof__gt=0,currency="XOF"),name="payment_positive_xof"),
            models.CheckConstraint(condition=Q(purpose="subscription",beneficiary="platform")|Q(purpose="rent",beneficiary="organization"),name="payment_beneficiary_matches"),
            models.CheckConstraint(condition=Q(state__in=["draft","cancelled","expired"]),name="payment_foundation_states"),
        ]

class SandboxCheckout(models.Model):
    intent = models.OneToOneField(PaymentIntent,on_delete=models.PROTECT,related_name="sandbox_checkout")
    token = models.CharField(max_length=160,unique=True,null=True,blank=True)
    checkout_url = models.URLField(max_length=300,blank=True)
    state = models.CharField(max_length=16,default="creating",choices=[("creating","Création"),("unknown","À rapprocher"),("pending","En attente"),("completed","Test réussi"),("cancelled","Annulé"),("failed","Échec")])
    created_at = models.DateTimeField(auto_now_add=True)
    checked_at = models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(state__in=["creating","unknown","pending","completed","cancelled","failed"]),name="sandbox_checkout_states")]


class LiveSubscriptionCheckout(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT)
    payer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    plan = models.ForeignKey("platformops.Plan", on_delete=models.PROTECT)
    billing = models.CharField(max_length=7, choices=[("monthly", "Mensuel"), ("annual", "Annuel")])
    amount_xof = models.PositiveBigIntegerField()
    request_key = models.UUIDField()
    state = models.CharField(max_length=12, default="creating")
    provider_id = models.UUIDField(null=True, blank=True, unique=True)
    transaction_id = models.UUIDField(null=True, blank=True, unique=True)
    checkout_url = models.URLField(max_length=300, blank=True)
    baseline = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    applied_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["payer", "request_key"], name="live_checkout_request_key"),
            models.UniqueConstraint(fields=["organization"], condition=Q(state__in=["creating", "unknown", "pending", "review"]), name="live_checkout_one_open_org"),
            models.CheckConstraint(condition=Q(amount_xof__gt=0, billing__in=["monthly", "annual"]), name="live_checkout_valid_quote"),
            models.CheckConstraint(condition=Q(state__in=["creating", "unknown", "pending", "review", "completed", "cancelled"]), name="live_checkout_valid_state"),
        ]
