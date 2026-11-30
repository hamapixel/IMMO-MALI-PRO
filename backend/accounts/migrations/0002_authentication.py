from django.db import migrations, models
from django.db.models import Q
from django.db.models.functions import Lower


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial")]
    operations = [
        migrations.AddField(model_name="user", name="account_type", field=models.CharField(choices=[("agency", "Agence immobilière"), ("owner", "Propriétaire indépendant"), ("client", "Client")], default="client", max_length=12)),
        migrations.AddField(model_name="user", name="phone", field=models.CharField(blank=True, max_length=16, null=True, unique=True)),
        migrations.AddField(model_name="user", name="display_name", field=models.CharField(blank=True, max_length=150)),
        migrations.AddField(model_name="user", name="mfa_seed", field=models.CharField(blank=True, editable=False, max_length=64)),
        migrations.AddField(model_name="user", name="mfa_enabled", field=models.BooleanField(default=False, editable=False)),
        migrations.AddField(model_name="user", name="mfa_last_counter", field=models.BigIntegerField(default=-1, editable=False)),
        migrations.AddField(model_name="user", name="recovery_hashes", field=models.JSONField(blank=True, default=list, editable=False)),
        migrations.AddConstraint(model_name="user", constraint=models.UniqueConstraint(Lower("email"), condition=~Q(email=""), name="accounts_unique_email_ci")),
    ]
