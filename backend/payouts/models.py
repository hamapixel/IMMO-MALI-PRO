import uuid
from django.conf import settings
from django.db import models

class Share(models.Model):
    operation=models.ForeignKey("rentals.Operation",on_delete=models.PROTECT,related_name="owner_shares")
    branch=models.ForeignKey("properties.Branch",on_delete=models.PROTECT,related_name="owner_shares")
    landlord=models.ForeignKey("clients.Client",on_delete=models.PROTECT,null=True,blank=True,related_name="owner_shares")
    mandate=models.ForeignKey("clients.Mandate",on_delete=models.PROTECT,null=True,blank=True)
    commission_kind=models.CharField(max_length=12,blank=True)
    commission_value=models.DecimalField(max_digits=14,decimal_places=2,default=0)
    gross=models.BigIntegerField()
    commission=models.BigIntegerField()
    review_reason=models.CharField(max_length=250,blank=True)
    event_at=models.DateTimeField()
    leg=models.PositiveSmallIntegerField(default=1)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["operation","leg"],name="owner_share_once"),models.CheckConstraint(condition=~models.Q(gross=0),name="owner_share_nonzero")]
        indexes=[models.Index(fields=["branch","landlord","event_at"],name="owner_share_scope_date")]

class Payout(models.Model):
    reference=models.UUIDField(default=uuid.uuid4,unique=True,editable=False)
    request_key=models.UUIDField(unique=True,editable=False)
    branch=models.ForeignKey("properties.Branch",on_delete=models.PROTECT,related_name="owner_payouts")
    landlord=models.ForeignKey("clients.Client",on_delete=models.PROTECT,related_name="owner_payouts")
    amount=models.PositiveBigIntegerField()
    method=models.CharField(max_length=8,choices=[("cash","Espèces"),("om","Orange Money"),("moov","Moov Money"),("bank","Banque")])
    note=models.CharField(max_length=500)
    external_reference=models.CharField(max_length=100,blank=True)
    state=models.CharField(max_length=10,choices=[("pending","En attente"),("paid","Reversé"),("rejected","Refusé"),("void","Annulé")],default="pending")
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="owner_payout_requests")
    created_at=models.DateTimeField(auto_now_add=True)
    paid_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name="owner_payout_paid")
    paid_at=models.DateTimeField(null=True,blank=True)
    decided_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name="owner_payout_decisions")
    decided_at=models.DateTimeField(null=True,blank=True)
    decision_reason=models.CharField(max_length=500,blank=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(amount__gt=0),name="owner_payout_positive")]

class Charge(models.Model):
    expense=models.OneToOneField("cashbook.ManualOperation",on_delete=models.PROTECT,related_name="owner_charge")
    landlord=models.ForeignKey("clients.Client",on_delete=models.PROTECT,related_name="owner_charges")
    note=models.CharField(max_length=500)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="owner_charges")
    event_at=models.DateTimeField(auto_now_add=True)
    voided_at=models.DateTimeField(null=True,blank=True)
    voided_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name="owner_charge_corrections")
    void_reason=models.CharField(max_length=500,blank=True)
