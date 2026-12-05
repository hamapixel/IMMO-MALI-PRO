from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("platformops", "0004_subscription_billing")]
    operations = [
        migrations.AddField(model_name="subscription", name="paid_periods",
                            field=models.JSONField(null=True, blank=True, default=None)),
    ]
