import uuid
from django.conf import settings
import django.db.models.deletion
from django.db import migrations, models

class Migration(migrations.Migration):
    initial=True
    dependencies=[("leases","0001_initial"),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name="RentDue",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("lease",models.ForeignKey(to="leases.lease",on_delete=django.db.models.deletion.PROTECT,related_name="rent_dues")),
            ("period",models.DateField()),
            ("due_on",models.DateField()),
            ("amount",models.PositiveBigIntegerField()),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.AddConstraint(model_name="rentdue",constraint=models.UniqueConstraint(fields=["lease","period"],name="rent_due_month_unique")),
        migrations.AddConstraint(model_name="rentdue",constraint=models.CheckConstraint(condition=models.Q(amount__gt=0),name="rent_due_positive")),
        migrations.CreateModel(name="Operation",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("lease",models.ForeignKey(to="leases.lease",on_delete=django.db.models.deletion.PROTECT,related_name="rent_operations")),
            ("due",models.ForeignKey(to="rentals.rentdue",on_delete=django.db.models.deletion.PROTECT,related_name="operations", null=True, blank=True)),
            ("reference",models.UUIDField(default=uuid.uuid4, unique=True, editable=False)),
            ("request_key",models.UUIDField(unique=True, editable=False)),
            ("kind",models.CharField(max_length=20, choices=[("rent","Loyer"),("deposit","Caution"),("advance","Avance"),("apply","Imputation avance"),("refund_deposit","Restitution caution"),("retain_deposit","Retenue caution"),("refund_advance","Restitution avance")])),
            ("amount",models.PositiveBigIntegerField()),
            ("method",models.CharField(max_length=16, choices=[("cash","Espèces"),("om","Orange Money"),("moov","Moov Money"),("bank","Virement bancaire"),("internal","Interne")])),
            ("note",models.CharField(max_length=500, blank=True)),
            ("external_reference",models.CharField(max_length=100, blank=True)),
            ("actor",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="rent_operations")),
            ("created_at",models.DateTimeField(auto_now_add=True)),
            ("voided_at",models.DateTimeField(null=True, blank=True)),
            ("voided_by",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="voided_rent_operations", null=True, blank=True)),
            ("void_reason",models.CharField(max_length=500, blank=True)),
        ]),
        migrations.AddConstraint(model_name="operation",constraint=models.CheckConstraint(condition=models.Q(amount__gt=0),name="rent_operation_positive")),
        migrations.AddConstraint(model_name="operation",constraint=models.CheckConstraint(condition=(models.Q(kind__in=["rent","apply"],due__isnull=False)|(~models.Q(kind__in=["rent","apply"])&models.Q(due__isnull=True))),name="rent_operation_due_kind")),
        migrations.AddConstraint(model_name="operation",constraint=models.CheckConstraint(condition=(models.Q(voided_at__isnull=True,voided_by__isnull=True,void_reason="")|(models.Q(voided_at__isnull=False,voided_by__isnull=False)&~models.Q(void_reason=""))),name="rent_operation_void_consistency")),
    ]
