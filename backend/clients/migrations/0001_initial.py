import uuid
import django.db.models.deletion
from django.db import migrations, models

def permissions(apps,schema_editor):
    Permission=apps.get_model("organizations","Permission")
    for code,label in [
        ("property.landlord.view","Consulter les bailleurs"),
        ("property.landlord.manage","Gérer les bailleurs"),
        ("property.mandate.manage","Gérer les mandats et rattachements"),
    ]:
        Permission.objects.update_or_create(code=code,defaults={"label":label})

class Migration(migrations.Migration):
    initial=True
    dependencies=[("organizations","0002_seed"),("properties","0001_initial")]
    operations=[
        migrations.CreateModel(name="Client",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("organization",models.ForeignKey(to="organizations.organization",on_delete=django.db.models.deletion.PROTECT,related_name="clients")),
            ("reference",models.UUIDField(default=uuid.uuid4, unique=True, editable=False)),
            ("kind",models.CharField(max_length=12, choices=[("person","Particulier"),("company","Entreprise")], default="person")),
            ("first_name",models.CharField(max_length=100, blank=True)),
            ("last_name",models.CharField(max_length=100, blank=True)),
            ("company_name",models.CharField(max_length=150, blank=True)),
            ("phone",models.CharField(max_length=24, blank=True)),
            ("whatsapp",models.CharField(max_length=24, blank=True)),
            ("email",models.EmailField(blank=True)),
            ("address",models.CharField(max_length=250, blank=True)),
            ("birth_date",models.DateField(null=True, blank=True)),
            ("identity_kind",models.CharField(max_length=50, blank=True)),
            ("identity_number",models.CharField(max_length=100, blank=True)),
            ("is_landlord",models.BooleanField(default=False)),
            ("is_tenant",models.BooleanField(default=False)),
            ("active",models.BooleanField(default=True)),
            ("notes",models.TextField(blank=True)),
            ("members",models.ManyToManyField(to='organizations.membership', blank=True, related_name='assigned_clients')),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.AddConstraint(model_name="client",constraint=models.CheckConstraint(condition=models.Q(is_landlord=True)|models.Q(is_tenant=True),name="client_has_role")),
        migrations.CreateModel(name="Ownership",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("client",models.ForeignKey(to="clients.client",on_delete=django.db.models.deletion.PROTECT,related_name="ownerships")),
            ("property",models.ForeignKey(to="properties.property",on_delete=django.db.models.deletion.PROTECT,related_name="ownerships")),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.AddConstraint(model_name="ownership",constraint=models.UniqueConstraint(fields=["client","property"],name="client_property_unique")),
        migrations.CreateModel(name="Mandate",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("organization",models.ForeignKey(to="organizations.organization",on_delete=django.db.models.deletion.PROTECT,related_name="mandates")),
            ("ownership",models.ForeignKey(to="clients.ownership",on_delete=django.db.models.deletion.PROTECT,related_name="mandates")),
            ("reference",models.UUIDField(default=uuid.uuid4, unique=True, editable=False)),
            ("starts_on",models.DateField()),
            ("ends_on",models.DateField(null=True, blank=True)),
            ("commission_kind",models.CharField(max_length=12, choices=[("percent","Pourcentage"),("fixed","Montant fixe")])),
            ("commission_value",models.DecimalField(max_digits=14, decimal_places=2)),
            ("terms",models.TextField(blank=True)),
            ("status",models.CharField(max_length=12, choices=[("draft","Brouillon"),("active","Actif"),("ended","Terminé")], default="draft")),
            ("closed_reason",models.CharField(max_length=500, blank=True)),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.AddConstraint(model_name="mandate",constraint=models.CheckConstraint(condition=models.Q(ends_on__isnull=True)|models.Q(ends_on__gte=models.F("starts_on")),name="mandate_valid_dates")),
        migrations.AddConstraint(model_name="mandate",constraint=models.CheckConstraint(condition=models.Q(commission_value__gte=0),name="mandate_nonnegative_commission")),
        migrations.AddConstraint(model_name="mandate",constraint=models.CheckConstraint(condition=~models.Q(commission_kind="percent")|models.Q(commission_value__lte=100),name="mandate_percent_limit")),
        migrations.CreateModel(name="ClientDocument",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("client",models.ForeignKey(to="clients.client",on_delete=django.db.models.deletion.PROTECT,related_name="documents")),
            ("label",models.CharField(max_length=100)),
            ("data",models.BinaryField(editable=False)),
            ("size",models.PositiveIntegerField()),
            ("sha256",models.CharField(max_length=64, editable=False)),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.AddConstraint(model_name="clientdocument",constraint=models.UniqueConstraint(fields=["client","sha256"],name="client_document_unique")),
        migrations.RunPython(permissions,migrations.RunPython.noop),
    ]
