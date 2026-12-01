import uuid
from django.conf import settings
from django.db import models

class Sale(models.Model):
    organization = models.ForeignKey("organizations.Organization",on_delete=models.PROTECT,related_name="sales")
    branch = models.ForeignKey("properties.Branch",on_delete=models.PROTECT,related_name="sales")
    parcel = models.ForeignKey("land.Parcel",on_delete=models.PROTECT,related_name="sales",null=True,blank=True)
    property = models.ForeignKey("properties.Property",on_delete=models.PROTECT,related_name="sales",null=True,blank=True)
    unit = models.ForeignKey("properties.Unit",on_delete=models.PROTECT,related_name="sales",null=True,blank=True)
    reservation = models.OneToOneField("land.Reservation",on_delete=models.PROTECT,related_name="sale",null=True,blank=True)
    buyer = models.ForeignKey("clients.Client",on_delete=models.PROTECT,related_name="purchases")
    seller = models.ForeignKey("clients.Client",on_delete=models.PROTECT,related_name="sales_as_seller",null=True,blank=True)
    reference = models.UUIDField(default=uuid.uuid4,unique=True,editable=False)
    request_key = models.UUIDField(unique=True,editable=False)
    price_xof = models.PositiveBigIntegerField()
    commission_kind = models.CharField(max_length=8,choices=[("percent","Pourcentage"),("fixed","Forfait")],default="percent")
    commission_value = models.DecimalField(max_digits=14,decimal_places=2,default=0)
    authorization_reference = models.CharField(max_length=150,blank=True)
    terms = models.TextField(blank=True)
    snapshot = models.JSONField(default=dict)
    state = models.CharField(max_length=12,choices=[("active","Sous contrat"),("completed","Clôturée"),("cancelled","Annulée")],default="active")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="sales_created")
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True,blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="sales_closed",null=True,blank=True)
    closed_reason = models.CharField(max_length=500,blank=True)
    formalities_reference = models.CharField(max_length=150,blank=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=(models.Q(parcel__isnull=False,property__isnull=True,unit__isnull=True)|models.Q(parcel__isnull=True,property__isnull=False)),name="sale_one_asset"), models.CheckConstraint(condition=models.Q(price_xof__gt=0,commission_value__gte=0),name="sale_positive_price"), models.UniqueConstraint(fields=["parcel"],condition=models.Q(parcel__isnull=False,state__in=["active","completed"]),name="sale_unique_parcel"), models.UniqueConstraint(fields=["property"],condition=models.Q(property__isnull=False,unit__isnull=True,state__in=["active","completed"]),name="sale_unique_property"), models.UniqueConstraint(fields=["unit"],condition=models.Q(unit__isnull=False,state__in=["active","completed"]),name="sale_unique_unit"), models.CheckConstraint(condition=(models.Q(state="active",closed_at__isnull=True,closed_by__isnull=True)|(~models.Q(state="active")&models.Q(closed_at__isnull=False,closed_by__isnull=False))),name="sale_close_consistent")]

class Installment(models.Model):
    sale = models.ForeignKey("Sale",on_delete=models.PROTECT,related_name="installments")
    number = models.PositiveSmallIntegerField()
    due_on = models.DateField()
    amount = models.PositiveBigIntegerField()
    class Meta:
        constraints = [models.UniqueConstraint(fields=["sale","number"],name="sale_installment_number"), models.CheckConstraint(condition=models.Q(amount__gt=0,number__gt=0),name="sale_installment_positive")]

class Operation(models.Model):
    sale = models.ForeignKey("Sale",on_delete=models.PROTECT,related_name="operations")
    reference = models.UUIDField(default=uuid.uuid4,unique=True,editable=False)
    request_key = models.UUIDField(unique=True,editable=False)
    kind = models.CharField(max_length=8,choices=[("payment","Règlement de vente"),("remit","Reversement vendeur")])
    method = models.CharField(max_length=8,choices=[("cash","Espèces"),("om","Orange Money"),("moov","Moov Money"),("bank","Banque")])
    amount = models.PositiveBigIntegerField()
    note = models.CharField(max_length=500,blank=True)
    external_reference = models.CharField(max_length=100,blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="sale_operations_created")
    created_at = models.DateTimeField(auto_now_add=True)
    voided_at = models.DateTimeField(null=True,blank=True)
    voided_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="sale_operations_voided",null=True,blank=True)
    void_reason = models.CharField(max_length=500,blank=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0),name="sale_operation_positive"), models.CheckConstraint(condition=(models.Q(voided_at__isnull=True,voided_by__isnull=True)|models.Q(voided_at__isnull=False,voided_by__isnull=False)),name="sale_operation_void_consistent")]
