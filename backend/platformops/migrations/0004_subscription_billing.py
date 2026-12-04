from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("platformops", "0003_commercial_catalog")]
    operations = [
        migrations.AddField(
            model_name="subscription", name="billing",
            field=models.CharField(max_length=7, choices=[("monthly", "Mensuel"), ("annual", "Annuel")], blank=True, default=""),
        ),
    ]
