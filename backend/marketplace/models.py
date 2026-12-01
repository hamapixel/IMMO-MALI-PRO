import uuid
from django.conf import settings
from django.db import models

class Listing(models.Model):
    organization = models.ForeignKey("organizations.Organization",on_delete=models.PROTECT,related_name="listings")
    branch = models.ForeignKey("properties.Branch",on_delete=models.PROTECT,related_name="listings")
    property = models.ForeignKey("properties.Property",on_delete=models.PROTECT,related_name="listings",null=True,blank=True)
    unit = models.ForeignKey("properties.Unit",on_delete=models.PROTECT,related_name="listings",null=True,blank=True)
    parcel = models.ForeignKey("land.Parcel",on_delete=models.PROTECT,related_name="listings",null=True,blank=True)
    reference = models.UUIDField(default=uuid.uuid4,unique=True,editable=False)
    request_key = models.UUIDField(unique=True,editable=False)
    offer = models.CharField(max_length=4,choices=[("rent","Location"),("sale","Vente")])
    title = models.CharField(max_length=150)
    description = models.TextField()
    price_xof = models.PositiveBigIntegerField()
    deposit_xof = models.PositiveBigIntegerField(default=0)
    advance_xof = models.PositiveBigIntegerField(default=0)
    fees_xof = models.PositiveBigIntegerField(default=0)
    bedrooms = models.PositiveSmallIntegerField(default=0)
    bathrooms = models.PositiveSmallIntegerField(default=0)
    features = models.CharField(max_length=500,blank=True)
    landmark = models.CharField(max_length=150,blank=True)
    phone = models.CharField(max_length=16)
    whatsapp = models.BooleanField(default=False)
    state = models.CharField(max_length=12,choices=[("draft","Brouillon"),("pending","À vérifier"),("published","Publiée"),("rejected","À corriger"),("withdrawn","Retirée"),("archived","Archivée")],default="draft")
    reason = models.CharField(max_length=500,blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="listings_created")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=(models.Q(parcel__isnull=False,property__isnull=True,unit__isnull=True,offer="sale")|models.Q(parcel__isnull=True,property__isnull=False)),name="listing_one_asset"), models.CheckConstraint(condition=models.Q(price_xof__gt=0),name="listing_positive_price"), models.UniqueConstraint(fields=["parcel","offer"],condition=models.Q(parcel__isnull=False)&~models.Q(state="archived"),name="listing_parcel_offer_unique"), models.UniqueConstraint(fields=["property","offer"],condition=models.Q(property__isnull=False,unit__isnull=True)&~models.Q(state="archived"),name="listing_property_offer_unique"), models.UniqueConstraint(fields=["unit","offer"],condition=models.Q(unit__isnull=False)&~models.Q(state="archived"),name="listing_unit_offer_unique")]

class ListingPhoto(models.Model):
    listing = models.ForeignKey("Listing",on_delete=models.PROTECT,related_name="photos")
    reference = models.UUIDField(default=uuid.uuid4,unique=True,editable=False)
    data = models.BinaryField(editable=False)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64,editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["listing","sha256"],name="listing_photo_unique")]
