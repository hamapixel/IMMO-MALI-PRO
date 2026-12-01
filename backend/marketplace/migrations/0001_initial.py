import uuid
from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion
class Migration(migrations.Migration):
    initial=True
    dependencies=[("properties","0002_sales_states"),("land","0002_sale_states"),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name="Listing",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("organization",models.ForeignKey(to="organizations.organization",on_delete=django.db.models.deletion.PROTECT,related_name="listings")),
            ("branch",models.ForeignKey(to="properties.branch",on_delete=django.db.models.deletion.PROTECT,related_name="listings")),
            ("property",models.ForeignKey(to="properties.property",on_delete=django.db.models.deletion.PROTECT,related_name="listings",null=True,blank=True)),
            ("unit",models.ForeignKey(to="properties.unit",on_delete=django.db.models.deletion.PROTECT,related_name="listings",null=True,blank=True)),
            ("parcel",models.ForeignKey(to="land.parcel",on_delete=django.db.models.deletion.PROTECT,related_name="listings",null=True,blank=True)),
            ("reference",models.UUIDField(default=uuid.uuid4,unique=True,editable=False)),
            ("request_key",models.UUIDField(unique=True,editable=False)),
            ("offer",models.CharField(max_length=4,choices=[("rent","Location"),("sale","Vente")])),
            ("title",models.CharField(max_length=150)),
            ("description",models.TextField()),
            ("price_xof",models.PositiveBigIntegerField()),
            ("deposit_xof",models.PositiveBigIntegerField(default=0)),
            ("advance_xof",models.PositiveBigIntegerField(default=0)),
            ("fees_xof",models.PositiveBigIntegerField(default=0)),
            ("bedrooms",models.PositiveSmallIntegerField(default=0)),
            ("bathrooms",models.PositiveSmallIntegerField(default=0)),
            ("features",models.CharField(max_length=500,blank=True)),
            ("landmark",models.CharField(max_length=150,blank=True)),
            ("phone",models.CharField(max_length=16)),
            ("whatsapp",models.BooleanField(default=False)),
            ("state",models.CharField(max_length=12,choices=[("draft","Brouillon"),("pending","À vérifier"),("published","Publiée"),("rejected","À corriger"),("withdrawn","Retirée"),("archived","Archivée")],default="draft")),
            ("reason",models.CharField(max_length=500,blank=True)),
            ("actor",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="listings_created")),
            ("created_at",models.DateTimeField(auto_now_add=True)),
            ("updated_at",models.DateTimeField(auto_now=True)),
            ("published_at",models.DateTimeField(null=True,blank=True)),
        ]),
        migrations.AddConstraint(model_name="listing",constraint=models.CheckConstraint(condition=(models.Q(parcel__isnull=False,property__isnull=True,unit__isnull=True,offer="sale")|models.Q(parcel__isnull=True,property__isnull=False)),name="listing_one_asset")),
        migrations.AddConstraint(model_name="listing",constraint=models.CheckConstraint(condition=models.Q(price_xof__gt=0),name="listing_positive_price")),
        migrations.AddConstraint(model_name="listing",constraint=models.UniqueConstraint(fields=["parcel","offer"],condition=models.Q(parcel__isnull=False)&~models.Q(state="archived"),name="listing_parcel_offer_unique")),
        migrations.AddConstraint(model_name="listing",constraint=models.UniqueConstraint(fields=["property","offer"],condition=models.Q(property__isnull=False,unit__isnull=True)&~models.Q(state="archived"),name="listing_property_offer_unique")),
        migrations.AddConstraint(model_name="listing",constraint=models.UniqueConstraint(fields=["unit","offer"],condition=models.Q(unit__isnull=False)&~models.Q(state="archived"),name="listing_unit_offer_unique")),
        migrations.CreateModel(name="ListingPhoto",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("listing",models.ForeignKey(to="marketplace.listing",on_delete=django.db.models.deletion.PROTECT,related_name="photos")),
            ("reference",models.UUIDField(default=uuid.uuid4,unique=True,editable=False)),
            ("data",models.BinaryField(editable=False)),
            ("size",models.PositiveIntegerField()),
            ("sha256",models.CharField(max_length=64,editable=False)),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.AddConstraint(model_name="listingphoto",constraint=models.UniqueConstraint(fields=["listing","sha256"],name="listing_photo_unique")),
    ]
