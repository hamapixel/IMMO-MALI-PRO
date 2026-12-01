import uuid
from django.conf import settings
from django.db import models

class Development(models.Model):
    organization = models.ForeignKey("organizations.Organization",on_delete=models.PROTECT,related_name="land_developments")
    branch = models.ForeignKey("properties.Branch",on_delete=models.PROTECT,related_name="land_developments")
    name = models.CharField(max_length=150)
    region = models.CharField(max_length=100)
    city = models.CharField(max_length=100)
    district = models.CharField(max_length=100,blank=True)
    reference = models.UUIDField(default=uuid.uuid4,unique=True,editable=False)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["branch","name"],name="land_development_name")]

class Series(models.Model):
    development = models.ForeignKey("Development",on_delete=models.PROTECT,related_name="series")
    code = models.CharField(max_length=60)
    name = models.CharField(max_length=150,blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["development","code"],name="land_series_code")]

class Parcel(models.Model):
    organization = models.ForeignKey("organizations.Organization",on_delete=models.PROTECT,related_name="land_parcels")
    branch = models.ForeignKey("properties.Branch",on_delete=models.PROTECT,related_name="land_parcels")
    series = models.ForeignKey("Series",on_delete=models.PROTECT,related_name="parcels",null=True,blank=True)
    seller = models.ForeignKey("clients.Client",on_delete=models.PROTECT,related_name="land_parcels",null=True,blank=True)
    reference = models.UUIDField(default=uuid.uuid4,unique=True,editable=False)
    code = models.CharField(max_length=80)
    name = models.CharField(max_length=150)
    area_m2 = models.PositiveIntegerField()
    price_xof = models.PositiveBigIntegerField()
    region = models.CharField(max_length=100)
    city = models.CharField(max_length=100)
    district = models.CharField(max_length=100,blank=True)
    latitude = models.DecimalField(max_digits=9,decimal_places=6,null=True,blank=True)
    longitude = models.DecimalField(max_digits=9,decimal_places=6,null=True,blank=True)
    title_kind = models.CharField(max_length=80,blank=True)
    title_reference = models.CharField(max_length=150,blank=True)
    authorization_reference = models.CharField(max_length=150,blank=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=12,choices=[("available","Disponible"),("reserved","Réservée"),("blocked","Bloquée"),("disputed","Litigieuse"),("selling","Sous contrat"),("sold","Vendue")],default="available")
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization","code"],name="land_parcel_code"), models.CheckConstraint(condition=models.Q(area_m2__gt=0,price_xof__gt=0),name="land_parcel_positive"), models.CheckConstraint(condition=(models.Q(latitude__isnull=True,longitude__isnull=True)|models.Q(latitude__isnull=False,longitude__isnull=False)),name="land_gps_pair")]
        indexes = [models.Index(fields=["organization","status"],name="land_parcel_scope_status")]

class Reservation(models.Model):
    parcel = models.ForeignKey("Parcel",on_delete=models.PROTECT,related_name="reservations")
    buyer = models.ForeignKey("clients.Client",on_delete=models.PROTECT,related_name="land_reservations")
    reference = models.UUIDField(default=uuid.uuid4,unique=True,editable=False)
    request_key = models.UUIDField(unique=True,editable=False)
    price_xof = models.PositiveBigIntegerField()
    expires_on = models.DateField()
    snapshot = models.JSONField(default=dict)
    note = models.CharField(max_length=500,blank=True)
    state = models.CharField(max_length=12,choices=[("active","Active"),("released","Libérée"),("expired","Expirée"),("converted","Convertie en vente")],default="active")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="land_reservations_created")
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True,blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="land_reservations_closed",null=True,blank=True)
    closed_reason = models.CharField(max_length=500,blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["parcel"],condition=models.Q(state="active"),name="land_one_active_reservation"), models.CheckConstraint(condition=models.Q(price_xof__gt=0),name="land_reservation_positive"), models.CheckConstraint(condition=(models.Q(state="active",closed_at__isnull=True,closed_by__isnull=True)|(~models.Q(state="active")&models.Q(closed_at__isnull=False,closed_by__isnull=False))),name="land_reservation_closed")]
        indexes = [models.Index(fields=["parcel","state"],name="land_reservation_scope")]

class LandDocument(models.Model):
    parcel = models.ForeignKey("Parcel",on_delete=models.PROTECT,related_name="documents")
    label = models.CharField(max_length=100)
    data = models.BinaryField(editable=False)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64,editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["parcel","sha256"],name="land_document_unique")]
