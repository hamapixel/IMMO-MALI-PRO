import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial=True
    dependencies=[("clients","0002_sales_roles"),("properties","0002_sales_states"),("land","0002_sale_states"),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name="Sale",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("organization",models.ForeignKey(to="organizations.organization",on_delete=django.db.models.deletion.PROTECT,related_name="sales")),
            ("branch",models.ForeignKey(to="properties.branch",on_delete=django.db.models.deletion.PROTECT,related_name="sales")),
            ("parcel",models.ForeignKey(to="land.parcel",on_delete=django.db.models.deletion.PROTECT,related_name="sales",null=True,blank=True)),
            ("property",models.ForeignKey(to="properties.property",on_delete=django.db.models.deletion.PROTECT,related_name="sales",null=True,blank=True)),
            ("unit",models.ForeignKey(to="properties.unit",on_delete=django.db.models.deletion.PROTECT,related_name="sales",null=True,blank=True)),
            ("reservation",models.OneToOneField(to="land.reservation",on_delete=django.db.models.deletion.PROTECT,related_name="sale",null=True,blank=True)),
            ("buyer",models.ForeignKey(to="clients.client",on_delete=django.db.models.deletion.PROTECT,related_name="purchases")),
            ("seller",models.ForeignKey(to="clients.client",on_delete=django.db.models.deletion.PROTECT,related_name="sales_as_seller",null=True,blank=True)),
            ("reference",models.UUIDField(default=uuid.uuid4,unique=True,editable=False)),
            ("request_key",models.UUIDField(unique=True,editable=False)),
            ("price_xof",models.PositiveBigIntegerField()),
            ("commission_kind",models.CharField(max_length=8,choices=[("percent","Pourcentage"),("fixed","Forfait")],default="percent")),
            ("commission_value",models.DecimalField(max_digits=14,decimal_places=2,default=0)),
            ("authorization_reference",models.CharField(max_length=150,blank=True)),
            ("terms",models.TextField(blank=True)),
            ("snapshot",models.JSONField(default=dict)),
            ("state",models.CharField(max_length=12,choices=[("active","Sous contrat"),("completed","Clôturée"),("cancelled","Annulée")],default="active")),
            ("actor",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="sales_created")),
            ("created_at",models.DateTimeField(auto_now_add=True)),
            ("closed_at",models.DateTimeField(null=True,blank=True)),
            ("closed_by",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="sales_closed",null=True,blank=True)),
            ("closed_reason",models.CharField(max_length=500,blank=True)),
            ("formalities_reference",models.CharField(max_length=150,blank=True)),
        ]),
        migrations.AddConstraint(model_name="sale",constraint=models.CheckConstraint(condition=(models.Q(parcel__isnull=False,property__isnull=True,unit__isnull=True)|models.Q(parcel__isnull=True,property__isnull=False)),name="sale_one_asset")),
        migrations.AddConstraint(model_name="sale",constraint=models.CheckConstraint(condition=models.Q(price_xof__gt=0,commission_value__gte=0),name="sale_positive_price")),
        migrations.AddConstraint(model_name="sale",constraint=models.UniqueConstraint(fields=["parcel"],condition=models.Q(parcel__isnull=False,state__in=["active","completed"]),name="sale_unique_parcel")),
        migrations.AddConstraint(model_name="sale",constraint=models.UniqueConstraint(fields=["property"],condition=models.Q(property__isnull=False,unit__isnull=True,state__in=["active","completed"]),name="sale_unique_property")),
        migrations.AddConstraint(model_name="sale",constraint=models.UniqueConstraint(fields=["unit"],condition=models.Q(unit__isnull=False,state__in=["active","completed"]),name="sale_unique_unit")),
        migrations.AddConstraint(model_name="sale",constraint=models.CheckConstraint(condition=(models.Q(state="active",closed_at__isnull=True,closed_by__isnull=True)|(~models.Q(state="active")&models.Q(closed_at__isnull=False,closed_by__isnull=False))),name="sale_close_consistent")),
        migrations.CreateModel(name="Installment",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("sale",models.ForeignKey(to="sales.sale",on_delete=django.db.models.deletion.PROTECT,related_name="installments")),
            ("number",models.PositiveSmallIntegerField()),
            ("due_on",models.DateField()),
            ("amount",models.PositiveBigIntegerField()),
        ]),
        migrations.AddConstraint(model_name="installment",constraint=models.UniqueConstraint(fields=["sale","number"],name="sale_installment_number")),
        migrations.AddConstraint(model_name="installment",constraint=models.CheckConstraint(condition=models.Q(amount__gt=0,number__gt=0),name="sale_installment_positive")),
        migrations.CreateModel(name="Operation",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("sale",models.ForeignKey(to="sales.sale",on_delete=django.db.models.deletion.PROTECT,related_name="operations")),
            ("reference",models.UUIDField(default=uuid.uuid4,unique=True,editable=False)),
            ("request_key",models.UUIDField(unique=True,editable=False)),
            ("kind",models.CharField(max_length=8,choices=[("payment","Règlement de vente"),("remit","Reversement vendeur")])),
            ("method",models.CharField(max_length=8,choices=[("cash","Espèces"),("om","Orange Money"),("moov","Moov Money"),("bank","Banque")])),
            ("amount",models.PositiveBigIntegerField()),
            ("note",models.CharField(max_length=500,blank=True)),
            ("external_reference",models.CharField(max_length=100,blank=True)),
            ("actor",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="sale_operations_created")),
            ("created_at",models.DateTimeField(auto_now_add=True)),
            ("voided_at",models.DateTimeField(null=True,blank=True)),
            ("voided_by",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="sale_operations_voided",null=True,blank=True)),
            ("void_reason",models.CharField(max_length=500,blank=True)),
        ]),
        migrations.AddConstraint(model_name="operation",constraint=models.CheckConstraint(condition=models.Q(amount__gt=0),name="sale_operation_positive")),
        migrations.AddConstraint(model_name="operation",constraint=models.CheckConstraint(condition=(models.Q(voided_at__isnull=True,voided_by__isnull=True)|models.Q(voided_at__isnull=False,voided_by__isnull=False)),name="sale_operation_void_consistent")),
    ]
