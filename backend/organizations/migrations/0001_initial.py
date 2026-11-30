import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL), ("accounts", "0002_authentication")]
    operations = [
        migrations.CreateModel(name="Organization", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("name", models.CharField(max_length=150)),
            ("kind", models.CharField(choices=[("agency", "Agence immobilière"), ("owner", "Propriétaire indépendant")], max_length=12)),
            ("active", models.BooleanField(default=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("founder", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="founded_organization", to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="Permission", fields=[
            ("code", models.CharField(max_length=80, primary_key=True, serialize=False)),
            ("label", models.CharField(max_length=150)),
        ]),
        migrations.CreateModel(name="Role", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=80)),
            ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="roles", to="organizations.organization")),
            ("permissions", models.ManyToManyField(blank=True, to="organizations.permission")),
        ]),
        migrations.CreateModel(name="Membership", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("active", models.BooleanField(default=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="memberships", to="organizations.organization")),
            ("user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="organization_memberships", to=settings.AUTH_USER_MODEL)),
            ("roles", models.ManyToManyField(blank=True, to="organizations.role")),
        ]),
        migrations.CreateModel(name="Invitation", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("email", models.EmailField(max_length=254)),
            ("token_digest", models.CharField(editable=False, max_length=64, unique=True)),
            ("expires_at", models.DateTimeField()),
            ("used_at", models.DateTimeField(blank=True, null=True)),
            ("revoked_at", models.DateTimeField(blank=True, null=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="invitations", to="organizations.organization")),
            ("roles", models.ManyToManyField(blank=True, to="organizations.role")),
        ]),
        migrations.CreateModel(name="AuditLog", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("action", models.CharField(max_length=80)),
            ("target", models.CharField(blank=True, max_length=100)),
            ("details", models.JSONField(default=dict)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="audit_logs", to="organizations.organization")),
        ], options={"ordering": ["-created_at", "-pk"]}),
        migrations.AddConstraint(model_name="role", constraint=models.UniqueConstraint(fields=("organization", "name"), name="org_role_name_unique")),
        migrations.AddConstraint(model_name="membership", constraint=models.UniqueConstraint(fields=("organization", "user"), name="org_member_unique")),
    ]
