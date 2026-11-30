from django.db import migrations, models

def preserve_free(apps, schema_editor):
    apps.get_model("platformops","Plan").objects.filter(monthly_xof=0).update(pricing_kind="free")

class Migration(migrations.Migration):
    dependencies = [("platformops","0002_plan_entitlements")]
    operations = [
        migrations.AddField(model_name="plan",name="annual_xof",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.AddField(model_name="plan",name="pricing_kind",field=models.CharField(max_length=8,choices=[("free","Gratuit"),("paid","Payant"),("quote","Sur devis")],default="paid")),
        migrations.AddField(model_name="plan",name="published",field=models.BooleanField(default=False)),
        migrations.AddField(model_name="plan",name="max_roles",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.AddField(model_name="plan",name="max_parcels",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.AddField(model_name="plan",name="max_lots",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.AddField(model_name="plan",name="max_clients",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.AddField(model_name="plan",name="max_contracts",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.AddField(model_name="plan",name="max_templates",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.AddField(model_name="plan",name="max_documents",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.AddField(model_name="plan",name="max_leases",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.AddField(model_name="plan",name="max_social_housing",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.AddField(model_name="plan",name="max_rent_to_own",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.RunPython(preserve_free,migrations.RunPython.noop),
    ]
