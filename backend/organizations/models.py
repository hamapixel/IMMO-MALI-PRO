import uuid
from django.conf import settings
from django.db import models


class Organization(models.Model):
    class Kind(models.TextChoices):
        AGENCY = "agency", "Agence immobilière"
        OWNER = "owner", "Propriétaire indépendant"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    founder = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="founded_organization")
    name = models.CharField(max_length=150)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Permission(models.Model):
    code = models.CharField(max_length=80, primary_key=True)
    label = models.CharField(max_length=150)


class Role(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="roles")
    name = models.CharField(max_length=80)
    permissions = models.ManyToManyField(Permission, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "name"], name="org_role_name_unique")]


class Membership(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="organization_memberships")
    active = models.BooleanField(default=True)
    roles = models.ManyToManyField(Role, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "user"], name="org_member_unique")]


class Invitation(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="invitations")
    email = models.EmailField()
    token_digest = models.CharField(max_length=64, unique=True, editable=False)
    roles = models.ManyToManyField(Role, blank=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AuditLog(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="audit_logs")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=80)
    target = models.CharField(max_length=100, blank=True)
    details = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-created_at", "-pk"]


class OrganizationBrand(models.Model):
    organization = models.OneToOneField(Organization, on_delete=models.CASCADE, related_name="brand")
    slogan = models.CharField(max_length=120, blank=True)
    logo = models.BinaryField(default=bytes, editable=False)
    banner = models.BinaryField(default=bytes, editable=False)
    version = models.UUIDField(default=uuid.uuid4)
