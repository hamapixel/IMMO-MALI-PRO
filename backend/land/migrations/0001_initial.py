import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial=True
    dependencies=[("clients","0002_sales_roles"),("properties","0001_initial"),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name="Development",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("organization",models.ForeignKey(to="organizations.organization",on_delete=django.db.models.deletion.PROTECT,related_name="land_developments")),
            ("branch",models.ForeignKey(to="properties.branch",on_delete=django.db.models.deletion.PROTECT,related_name="land_developments")),
            ("name",models.CharField(max_length=150)),
            ("region",models.CharField(max_length=100)),
            ("city",models.CharField(max_length=100)),
            ("district",models.CharField(max_length=100,blank=True)),
            ("reference",models.UUIDField(default=uuid.uuid4,unique=True,editable=False)),
            ("description",models.TextField(blank=True)),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.AddConstraint(model_name="development",constraint=models.UniqueConstraint(fields=["branch","name"],name="land_development_name")),

        migrations.CreateModel(name="Series",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("development",models.ForeignKey(to="land.development",on_delete=django.db.models.deletion.PROTECT,related_name="series")),
            ("code",models.CharField(max_length=60)),
            ("name",models.CharField(max_length=150,blank=True)),
        ]),
        migrations.AddConstraint(model_name="series",constraint=models.UniqueConstraint(fields=["development","code"],name="land_series_code")),

        migrations.CreateModel(name="Parcel",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("organization",models.ForeignKey(to="organizations.organization",on_delete=django.db.models.deletion.PROTECT,related_name="land_parcels")),
            ("branch",models.ForeignKey(to="properties.branch",on_delete=django.db.models.deletion.PROTECT,related_name="land_parcels")),
            ("series",models.ForeignKey(to="land.series",on_delete=django.db.models.deletion.PROTECT,related_name="parcels",null=True,blank=True)),
            ("seller",models.ForeignKey(to="clients.client",on_delete=django.db.models.deletion.PROTECT,related_name="land_parcels",null=True,blank=True)),
            ("reference",models.UUIDField(default=uuid.uuid4,unique=True,editable=False)),
            ("code",models.CharField(max_length=80)),
            ("name",models.CharField(max_length=150)),
            ("area_m2",models.PositiveIntegerField()),
            ("price_xof",models.PositiveBigIntegerField()),
            ("region",models.CharField(max_length=100)),
            ("city",models.CharField(max_length=100)),
            ("district",models.CharField(max_length=100,blank=True)),
            ("latitude",models.DecimalField(max_digits=9,decimal_places=6,null=True,blank=True)),
            ("longitude",models.DecimalField(max_digits=9,decimal_places=6,null=True,blank=True)),
            ("title_kind",models.CharField(max_length=80,blank=True)),
            ("title_reference",models.CharField(max_length=150,blank=True)),
            ("authorization_reference",models.CharField(max_length=150,blank=True)),
            ("description",models.TextField(blank=True)),
            ("status",models.CharField(max_length=12,choices=[("available","Disponible"),("reserved","Réservée"),("blocked","Bloquée"),("disputed","Litigieuse"),("sold","Vendue")],default="available")),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.AddConstraint(model_name="parcel",constraint=models.UniqueConstraint(fields=["organization","code"],name="land_parcel_code")),
        migrations.AddConstraint(model_name="parcel",constraint=models.CheckConstraint(condition=models.Q(area_m2__gt=0,price_xof__gt=0),name="land_parcel_positive")),
        migrations.AddConstraint(model_name="parcel",constraint=models.CheckConstraint(condition=(models.Q(latitude__isnull=True,longitude__isnull=True)|models.Q(latitude__isnull=False,longitude__isnull=False)),name="land_gps_pair")),
        migrations.AddIndex(model_name="parcel",index=models.Index(fields=["organization","status"],name="land_parcel_scope_status")),
        migrations.CreateModel(name="Reservation",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("parcel",models.ForeignKey(to="land.parcel",on_delete=django.db.models.deletion.PROTECT,related_name="reservations")),
            ("buyer",models.ForeignKey(to="clients.client",on_delete=django.db.models.deletion.PROTECT,related_name="land_reservations")),
            ("reference",models.UUIDField(default=uuid.uuid4,unique=True,editable=False)),
            ("request_key",models.UUIDField(unique=True,editable=False)),
            ("price_xof",models.PositiveBigIntegerField()),
            ("expires_on",models.DateField()),
            ("snapshot",models.JSONField(default=dict)),
            ("note",models.CharField(max_length=500,blank=True)),
            ("state",models.CharField(max_length=12,choices=[("active","Active"),("released","Libérée"),("expired","Expirée")],default="active")),
            ("actor",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="land_reservations_created")),
            ("created_at",models.DateTimeField(auto_now_add=True)),
            ("closed_at",models.DateTimeField(null=True,blank=True)),
            ("closed_by",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="land_reservations_closed",null=True,blank=True)),
            ("closed_reason",models.CharField(max_length=500,blank=True)),
        ]),
        migrations.AddConstraint(model_name="reservation",constraint=models.UniqueConstraint(fields=["parcel"],condition=models.Q(state="active"),name="land_one_active_reservation")),
        migrations.AddConstraint(model_name="reservation",constraint=models.CheckConstraint(condition=models.Q(price_xof__gt=0),name="land_reservation_positive")),
        migrations.AddConstraint(model_name="reservation",constraint=models.CheckConstraint(condition=(models.Q(state="active",closed_at__isnull=True,closed_by__isnull=True)|(~models.Q(state="active")&models.Q(closed_at__isnull=False,closed_by__isnull=False))),name="land_reservation_closed")),
        migrations.AddIndex(model_name="reservation",index=models.Index(fields=["parcel","state"],name="land_reservation_scope")),
        migrations.CreateModel(name="LandDocument",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("parcel",models.ForeignKey(to="land.parcel",on_delete=django.db.models.deletion.PROTECT,related_name="documents")),
            ("label",models.CharField(max_length=100)),
            ("data",models.BinaryField(editable=False)),
            ("size",models.PositiveIntegerField()),
            ("sha256",models.CharField(max_length=64,editable=False)),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.AddConstraint(model_name="landdocument",constraint=models.UniqueConstraint(fields=["parcel","sha256"],name="land_document_unique")),

    ]
