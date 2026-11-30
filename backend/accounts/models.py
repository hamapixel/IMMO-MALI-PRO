from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower
from django.db.models import Q
from django.utils.crypto import salted_hmac


class User(AbstractUser):
    class AccountType(models.TextChoices):
        AGENCY = "agency", "Agence immobilière"
        OWNER = "owner", "Propriétaire indépendant"
        CLIENT = "client", "Client"

    account_type = models.CharField(max_length=12, choices=AccountType.choices, default=AccountType.CLIENT)
    phone = models.CharField(max_length=16, null=True, blank=True, unique=True)
    display_name = models.CharField(max_length=150, blank=True)
    mfa_seed = models.CharField(max_length=64, blank=True, editable=False)
    mfa_enabled = models.BooleanField(default=False, editable=False)
    mfa_last_counter = models.BigIntegerField(default=-1, editable=False)
    recovery_hashes = models.JSONField(default=list, blank=True, editable=False)

    class Meta(AbstractUser.Meta):
        constraints = [
            models.UniqueConstraint(Lower("email"), condition=~Q(email=""), name="accounts_unique_email_ci"),
        ]

    auth_version = models.PositiveBigIntegerField(default=0, editable=False)

    def _get_session_auth_hash(self, secret=None):
        if not self.auth_version:
            return super()._get_session_auth_hash(secret=secret)
        return salted_hmac("immo.auth.version.v1", f"{self.password}:{self.auth_version}", secret=secret, algorithm="sha256").hexdigest()

    @property
    def requires_mfa(self):
        return self.is_superuser or self.is_staff or self.account_type in {"agency", "owner"} or self.mfa_enabled or (self.pk is not None and self.organization_memberships.filter(active=True, organization__active=True).exists())
