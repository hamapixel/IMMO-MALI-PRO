import uuid
import django.db.models.deletion
from django.db import migrations, models

class Migration(migrations.Migration):
    initial=True
    dependencies=[("clients","0001_initial"),("properties","0001_initial")]
    operations=[
        migrations.CreateModel(name="ContractTemplate",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("organization",models.ForeignKey(to="organizations.organization",on_delete=django.db.models.deletion.PROTECT,related_name="contract_templates")),
            ("name",models.CharField(max_length=100)),
            ("header",models.CharField(max_length=250, blank=True)),
            ("clauses",models.TextField(blank=True)),
            ("logo",models.TextField(blank=True)),
            ("active",models.BooleanField(default=True)),
        ]),
        migrations.AddConstraint(model_name="contracttemplate",constraint=models.UniqueConstraint(fields=["organization","name"],name="lease_template_unique")),
        migrations.CreateModel(name="Lease",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("organization",models.ForeignKey(to="organizations.organization",on_delete=django.db.models.deletion.PROTECT,related_name="leases")),
            ("reference",models.UUIDField(default=uuid.uuid4, unique=True, editable=False)),
            ("tenant",models.ForeignKey(to="clients.client",on_delete=django.db.models.deletion.PROTECT,related_name="leases")),
            ("property",models.ForeignKey(to="properties.property",on_delete=django.db.models.deletion.PROTECT,related_name="leases")),
            ("unit",models.ForeignKey(to="properties.unit",on_delete=django.db.models.deletion.PROTECT,related_name="leases", null=True, blank=True)),
            ("template",models.ForeignKey(to="leases.contracttemplate",on_delete=django.db.models.deletion.PROTECT,related_name="leases", null=True, blank=True)),
            ("previous",models.ForeignKey(to="leases.lease",on_delete=django.db.models.deletion.PROTECT,related_name="renewals", null=True, blank=True)),
            ("mandate",models.ForeignKey(to="clients.mandate",on_delete=django.db.models.deletion.PROTECT,related_name="leases", null=True, blank=True)),
            ("starts_on",models.DateField()),
            ("ends_on",models.DateField(null=True, blank=True)),
            ("rent_xof",models.PositiveBigIntegerField()),
            ("deposit_xof",models.PositiveBigIntegerField(default=0)),
            ("advance_xof",models.PositiveBigIntegerField(default=0)),
            ("due_day",models.PositiveSmallIntegerField(default=1)),
            ("terms",models.TextField(blank=True)),
            ("status",models.CharField(max_length=12, choices=[("draft","Brouillon"),("active","Actif"),("ended","Terminé"),("cancelled","Annulé")], default="draft")),
            ("closed_reason",models.CharField(max_length=500, blank=True)),
            ("closed_on",models.DateField(null=True, blank=True)),
            ("snapshot",models.JSONField(default=dict, blank=True)),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.AddConstraint(model_name="lease",constraint=models.CheckConstraint(condition=models.Q(ends_on__isnull=True)|models.Q(ends_on__gte=models.F("starts_on")),name="lease_valid_dates")),
        migrations.AddConstraint(model_name="lease",constraint=models.CheckConstraint(condition=models.Q(due_day__gte=1,due_day__lte=31),name="lease_due_day")),
        migrations.AddConstraint(model_name="lease",constraint=models.CheckConstraint(condition=models.Q(rent_xof__gt=0),name="lease_positive_rent")),
        migrations.AddConstraint(model_name="lease",constraint=models.UniqueConstraint(fields=["property"],condition=models.Q(status="active",unit__isnull=True),name="lease_active_property_unique")),
        migrations.AddConstraint(model_name="lease",constraint=models.UniqueConstraint(fields=["unit"],condition=models.Q(status="active",unit__isnull=False),name="lease_active_unit_unique")),
    ]
