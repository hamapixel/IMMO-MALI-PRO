import uuid
import django.db.models.deletion
from django.db import migrations, models

def seed_main(apps, schema_editor):
    Branch=apps.get_model("properties","Branch")
    Organization=apps.get_model("organizations","Organization")
    for org in Organization.objects.iterator():
        Branch.objects.get_or_create(organization=org,is_main=True,defaults={"name":"Siège principal"})

class Migration(migrations.Migration):
    initial=True
    dependencies=[("organizations","0002_seed")]
    operations=[
        migrations.CreateModel(name="Branch",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("organization",models.ForeignKey(to="organizations.organization",on_delete=django.db.models.deletion.PROTECT,related_name="branches")),
            ("name",models.CharField(max_length=150)),
            ("city",models.CharField(max_length=100, blank=True)),
            ("address",models.CharField(max_length=250, blank=True)),
            ("is_main",models.BooleanField(default=False)),
            ("active",models.BooleanField(default=True)),
            ("members",models.ManyToManyField(to='organizations.membership', blank=True, related_name='assigned_branches')),
        ]),
        migrations.CreateModel(name="Property",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("organization",models.ForeignKey(to="organizations.organization",on_delete=django.db.models.deletion.PROTECT,related_name="properties")),
            ("branch",models.ForeignKey(to="properties.branch",on_delete=django.db.models.deletion.PROTECT,related_name="properties")),
            ("reference",models.UUIDField(default=uuid.uuid4, unique=True, editable=False)),
            ("name",models.CharField(max_length=150)),
            ("kind",models.CharField(max_length=16, choices=[["villa","Villa"],["house","Maison"],["building","Immeuble"],["compound","Concession"],["apartment","Appartement"],["room","Chambre"],["shop","Boutique"],["warehouse","Magasin"],["office","Bureau"]])),
            ("status",models.CharField(max_length=16, choices=[["available","Disponible"],["occupied","Occupé"],["maintenance","En travaux"],["inactive","Indisponible"]], default="available")),
            ("rent_xof",models.PositiveBigIntegerField(default=0)),
            ("sale_xof",models.PositiveBigIntegerField(default=0)),
            ("area_m2",models.PositiveIntegerField(null=True, blank=True)),
            ("description",models.TextField(blank=True)),
            ("region",models.CharField(max_length=100)),
            ("city",models.CharField(max_length=100)),
            ("commune",models.CharField(max_length=100, blank=True)),
            ("district",models.CharField(max_length=100, blank=True)),
            ("landmark",models.CharField(max_length=200, blank=True)),
            ("latitude",models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)),
            ("longitude",models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)),
            ("container",models.BooleanField(default=False)),
            ("members",models.ManyToManyField(to='organizations.membership', blank=True, related_name='assigned_properties')),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.CreateModel(name="Unit",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("property",models.ForeignKey(to="properties.property",on_delete=django.db.models.deletion.PROTECT,related_name="units")),
            ("reference",models.UUIDField(default=uuid.uuid4, unique=True, editable=False)),
            ("name",models.CharField(max_length=150)),
            ("kind",models.CharField(max_length=16, choices=[["villa","Villa"],["house","Maison"],["building","Immeuble"],["compound","Concession"],["apartment","Appartement"],["room","Chambre"],["shop","Boutique"],["warehouse","Magasin"],["office","Bureau"]])),
            ("status",models.CharField(max_length=16, choices=[["available","Disponible"],["occupied","Occupé"],["maintenance","En travaux"],["inactive","Indisponible"]], default="available")),
            ("rent_xof",models.PositiveBigIntegerField(default=0)),
            ("sale_xof",models.PositiveBigIntegerField(default=0)),
            ("area_m2",models.PositiveIntegerField(null=True, blank=True)),
            ("description",models.TextField(blank=True)),
        ]),
        migrations.CreateModel(name="Photo",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("property",models.ForeignKey(to="properties.property",on_delete=django.db.models.deletion.PROTECT,related_name="photos")),
            ("data",models.BinaryField(editable=False)),
            ("mime",models.CharField(max_length=20)),
            ("size",models.PositiveIntegerField()),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.AddConstraint(model_name="branch",constraint=models.UniqueConstraint(fields=["organization","name"],name="property_branch_name_unique")),
        migrations.AddConstraint(model_name="branch",constraint=models.UniqueConstraint(fields=["organization"],condition=models.Q(is_main=True),name="property_one_main_branch")),
        migrations.RunPython(seed_main,migrations.RunPython.noop),
    ]
