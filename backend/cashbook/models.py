import uuid
from django.conf import settings
from django.db import models

METHODS=[("cash","Espèces"),("om","Orange Money"),("moov","Moov Money"),("bank","Banque")]
CATEGORIES=[("other_income","Recettes diverses"),("maintenance","Entretien / travaux"),("utilities","Eau / électricité"),("transport","Transport"),("office","Fournitures"),("salary","Personnel"),("tax","Taxes / frais"),("other_expense","Autres dépenses"),("transfer","Transfert interne"),("opening","Fonds initial")]

class CashDay(models.Model):
    branch = models.ForeignKey("properties.Branch", on_delete=models.PROTECT, related_name="cash_days")
    day = models.DateField()
    opening_count = models.PositiveBigIntegerField()
    opening_expected = models.BigIntegerField()
    opening_reason = models.CharField(max_length=500, blank=True)
    opened_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cash_days_opened")
    opened_at = models.DateTimeField(auto_now_add=True)
    closing_count = models.PositiveBigIntegerField(null=True, blank=True)
    closing_expected = models.BigIntegerField(null=True, blank=True)
    closing_reason = models.CharField(max_length=500, blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cash_days_closed", null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["branch","day"],name="cash_one_day_branch"), models.CheckConstraint(condition=(models.Q(closed_at__isnull=True,closed_by__isnull=True,closing_count__isnull=True,closing_expected__isnull=True)|models.Q(closed_at__isnull=False,closed_by__isnull=False,closing_count__isnull=False,closing_expected__isnull=False)),name="cash_day_close_consistent")]

class ManualOperation(models.Model):
    branch = models.ForeignKey("properties.Branch", on_delete=models.PROTECT, related_name="cash_manual_operations")
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    request_key = models.UUIDField(unique=True, editable=False)
    kind = models.CharField(max_length=12, choices=[("income","Recette diverse"),("expense","Dépense"),("transfer","Transfert"),("opening","Fonds initial")])
    method = models.CharField(max_length=8, choices=METHODS)
    destination = models.CharField(max_length=8, choices=METHODS, blank=True)
    amount = models.PositiveBigIntegerField()
    category = models.CharField(max_length=24, choices=CATEGORIES)
    note = models.CharField(max_length=500)
    external_reference = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=10, choices=[("pending","En attente"),("posted","Validée"),("void","Annulée"),("rejected","Refusée")], default="pending")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cash_manual_created")
    created_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cash_manual_decided", null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.CharField(max_length=500, blank=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0),name="cash_manual_positive"), models.UniqueConstraint(fields=["branch","method"],condition=models.Q(kind="opening"),name="cash_one_baseline_account")]

class Entry(models.Model):
    branch = models.ForeignKey("properties.Branch", on_delete=models.PROTECT, related_name="cash_entries")
    method = models.CharField(max_length=8, choices=METHODS)
    amount = models.BigIntegerField()
    category = models.CharField(max_length=24)
    label = models.CharField(max_length=250)
    event_at = models.DateTimeField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cash_entries")
    rental = models.ForeignKey("rentals.Operation", on_delete=models.PROTECT, related_name="cash_entries", null=True, blank=True)
    manual = models.ForeignKey("ManualOperation", on_delete=models.PROTECT, related_name="entries", null=True, blank=True)
    payout = models.ForeignKey("payouts.Payout", on_delete=models.PROTECT, related_name="cash_entries", null=True, blank=True)
    sale_operation = models.ForeignKey("sales.Operation", on_delete=models.PROTECT, related_name="cash_entries", null=True, blank=True)
    leg = models.PositiveSmallIntegerField(default=1)
    class Meta:
        constraints = [models.CheckConstraint(condition=~models.Q(amount=0),name="cash_entry_nonzero"), models.CheckConstraint(condition=(models.Q(rental__isnull=False,manual__isnull=True,payout__isnull=True,sale_operation__isnull=True)|models.Q(rental__isnull=True,manual__isnull=False,payout__isnull=True,sale_operation__isnull=True)|models.Q(rental__isnull=True,manual__isnull=True,payout__isnull=False,sale_operation__isnull=True)|models.Q(rental__isnull=True,manual__isnull=True,payout__isnull=True,sale_operation__isnull=False)),name="cash_entry_one_source"), models.UniqueConstraint(fields=["rental","leg"],name="cash_rental_leg_unique"), models.UniqueConstraint(fields=["manual","leg"],name="cash_manual_leg_unique"), models.UniqueConstraint(fields=["payout","leg"],name="cash_payout_leg_unique"), models.UniqueConstraint(fields=["sale_operation","leg"],name="cash_sale_leg_unique")]
        indexes = [models.Index(fields=["branch","event_at"],name="cash_branch_date_idx")]
