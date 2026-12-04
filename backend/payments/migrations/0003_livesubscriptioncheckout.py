import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("payments", "0002_sandboxcheckout"), ("platformops", "0003_commercial_catalog"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="LiveSubscriptionCheckout",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("billing", models.CharField(choices=[("monthly", "Mensuel"), ("annual", "Annuel")], max_length=7)),
                ("amount_xof", models.PositiveBigIntegerField()),
                ("request_key", models.UUIDField()),
                ("state", models.CharField(default="creating", max_length=12)),
                ("provider_id", models.UUIDField(blank=True, null=True, unique=True)),
                ("transaction_id", models.UUIDField(blank=True, null=True, unique=True)),
                ("checkout_url", models.URLField(blank=True, max_length=300)),
                ("baseline", models.JSONField(default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("checked_at", models.DateTimeField(blank=True, null=True)),
                ("applied_at", models.DateTimeField(blank=True, null=True)),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="organizations.organization")),
                ("payer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
                ("plan", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="platformops.plan")),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=("payer", "request_key"), name="live_checkout_request_key"),
                models.UniqueConstraint(condition=models.Q(state__in=["creating", "unknown", "pending", "review"]), fields=("organization",), name="live_checkout_one_open_org"),
                models.CheckConstraint(condition=models.Q(amount_xof__gt=0, billing__in=["monthly", "annual"]), name="live_checkout_valid_quote"),
                models.CheckConstraint(condition=models.Q(state__in=["creating", "unknown", "pending", "review", "completed", "cancelled"]), name="live_checkout_valid_state"),
            ]},
        ),
    ]
