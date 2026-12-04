import uuid
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("organizations", "0005_tasks")]
    operations = [
        migrations.CreateModel(
            name="OrganizationBrand",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("slogan", models.CharField(blank=True, max_length=120)),
                ("logo", models.BinaryField(default=bytes, editable=False)),
                ("banner", models.BinaryField(default=bytes, editable=False)),
                ("version", models.UUIDField(default=uuid.uuid4)),
                ("organization", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="brand", to="organizations.organization")),
            ],
        ),
    ]
