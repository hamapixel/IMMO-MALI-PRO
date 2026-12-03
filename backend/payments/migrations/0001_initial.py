import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL), ("organizations","0001_initial")]
    operations = [
        migrations.CreateModel(
            name="PaymentIntent",
            fields=[
                ("id",models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False,serialize=False)),
                ("organization",models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to="organizations.organization")),
                ("payer",models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),
                ("purpose",models.CharField(max_length=16,choices=[("subscription","Abonnement"),("rent","Loyer")])),
                ("beneficiary",models.CharField(max_length=16,choices=[("platform","BTDIGIT"),("organization","Organisation")])),
                ("target",models.CharField(max_length=100)),
                ("amount_xof",models.PositiveBigIntegerField()),
                ("currency",models.CharField(max_length=3,default="XOF",editable=False)),
                ("request_key",models.UUIDField()),
                ("state",models.CharField(max_length=16,choices=[("draft","Préparé"),("cancelled","Annulé"),("expired","Expiré")],default="draft")),
                ("created_at",models.DateTimeField(auto_now_add=True)),
                ("expires_at",models.DateTimeField()),
            ],
            options={"constraints":[
                models.UniqueConstraint(fields=["payer","request_key"],name="payment_intent_idempotency"),
                models.UniqueConstraint(fields=["organization","purpose","target"],condition=models.Q(state="draft"),name="payment_one_draft_target"),
                models.CheckConstraint(condition=models.Q(amount_xof__gt=0,currency="XOF"),name="payment_positive_xof"),
                models.CheckConstraint(condition=models.Q(purpose="subscription",beneficiary="platform")|models.Q(purpose="rent",beneficiary="organization"),name="payment_beneficiary_matches"),
                models.CheckConstraint(condition=models.Q(state__in=["draft","cancelled","expired"]),name="payment_foundation_states"),
            ]},
        ),
    ]
