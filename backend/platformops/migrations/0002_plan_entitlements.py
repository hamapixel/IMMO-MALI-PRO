import platformops.entitlements
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("platformops","0001_initial")]
    operations = [
        migrations.AddField(model_name="plan",name="modules",field=models.JSONField(default=platformops.entitlements.default_modules)),
        migrations.AddField(model_name="plan",name="max_agencies",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.AddField(model_name="plan",name="max_agents",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.AddField(model_name="plan",name="max_properties",field=models.PositiveIntegerField(null=True,blank=True)),
        migrations.AddField(model_name="plan",name="max_listings",field=models.PositiveIntegerField(null=True,blank=True)),
    ]
