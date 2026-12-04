from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("properties", "0002_sales_states")]
    operations = [
        migrations.AddField(model_name="property", name="bedrooms", field=models.PositiveSmallIntegerField(blank=True, null=True)),
        migrations.AddField(model_name="property", name="living_rooms", field=models.PositiveSmallIntegerField(blank=True, null=True)),
        migrations.AddField(model_name="property", name="bathroom_location", field=models.CharField(blank=True, choices=[("", "Non renseignée"), ("inside", "Intérieure"), ("outside", "Extérieure"), ("none", "Sans douche")], default="", max_length=12)),
        migrations.AddField(model_name="property", name="bathroom_access", field=models.CharField(blank=True, choices=[("", "Non renseigné"), ("private", "Privée"), ("shared", "Commune")], default="", max_length=12)),
        migrations.AddField(model_name="unit", name="bedrooms", field=models.PositiveSmallIntegerField(blank=True, null=True)),
        migrations.AddField(model_name="unit", name="living_rooms", field=models.PositiveSmallIntegerField(blank=True, null=True)),
        migrations.AddField(model_name="unit", name="bathroom_location", field=models.CharField(blank=True, choices=[("", "Non renseignée"), ("inside", "Intérieure"), ("outside", "Extérieure"), ("none", "Sans douche")], default="", max_length=12)),
        migrations.AddField(model_name="unit", name="bathroom_access", field=models.CharField(blank=True, choices=[("", "Non renseigné"), ("private", "Privée"), ("shared", "Commune")], default="", max_length=12)),
    ]
