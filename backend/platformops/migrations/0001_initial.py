import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = [("organizations", "0002_seed"), ("accounts", "0003_auth_version")]
    operations = [
        migrations.CreateModel(name="Dossier", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("status", models.CharField(choices=[("draft","À compléter"),("submitted","À vérifier"),("approved","Vérifié"),("rejected","À corriger")], default="draft", max_length=12)),
            ("address", models.CharField(blank=True,max_length=250)),
            ("reference", models.CharField(blank=True,max_length=120)),
            ("reason", models.CharField(blank=True,max_length=500)),
            ("submitted_at", models.DateTimeField(blank=True,null=True)),
            ("reviewed_at", models.DateTimeField(blank=True,null=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("organization", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="verification", to="organizations.organization")),
            ("reviewer", models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="Evidence", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("label", models.CharField(max_length=100)),
            ("data", models.BinaryField(editable=False)),
            ("size", models.PositiveIntegerField()),
            ("sha256", models.CharField(editable=False,max_length=64)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("dossier", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name="documents",to="platformops.dossier")),
        ]),
        migrations.CreateModel(name="PlatformAudit", fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("action",models.CharField(max_length=80)),("target",models.CharField(max_length=100)),
            ("details",models.JSONField(default=dict)),("created_at",models.DateTimeField(auto_now_add=True)),
            ("actor",models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),
        ], options={"ordering":["-created_at","-pk"]}),
        migrations.CreateModel(name="Plan",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("name",models.CharField(max_length=80,unique=True)),
            ("monthly_xof",models.PositiveIntegerField()),
            ("trial_days",models.PositiveSmallIntegerField(default=0)),
            ("active",models.BooleanField(default=True)),
        ]),
        migrations.CreateModel(name="Subscription",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("starts_on",models.DateField()),("ends_on",models.DateField()),
            ("organization",models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,related_name="platform_subscription",to="organizations.organization")),
            ("plan",models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to="platformops.plan")),
        ]),
        migrations.AddConstraint(model_name="subscription",constraint=models.CheckConstraint(condition=models.Q(ends_on__gte=models.F("starts_on")),name="subscription_valid_dates")),
    ]
