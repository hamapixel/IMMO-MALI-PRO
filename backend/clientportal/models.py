import uuid
from django.conf import settings
from django.db import models

class AccessGrant(models.Model):
    client = models.ForeignKey("clients.Client",on_delete=models.PROTECT,related_name="portal_grants")
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name="client_portal_grants")
    token_digest = models.CharField(max_length=64,unique=True,editable=False)
    state = models.CharField(max_length=10,choices=[("issued","Code émis"),("pending","À vérifier"),("active","Actif"),("revoked","Révoqué")],default="issued")
    expires_at = models.DateTimeField()
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="portal_grants_issued")
    created_at = models.DateTimeField(auto_now_add=True)
    claimed_at = models.DateTimeField(null=True,blank=True)
    approved_at = models.DateTimeField(null=True,blank=True)
    revoked_at = models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["client"],condition=models.Q(state__in=["issued","pending","active"]),name="portal_one_live_grant"),
            models.CheckConstraint(condition=(models.Q(state="issued",user__isnull=True,claimed_at__isnull=True,approved_at__isnull=True,revoked_at__isnull=True)|models.Q(state="pending",user__isnull=False,claimed_at__isnull=False,approved_at__isnull=True,revoked_at__isnull=True)|models.Q(state="active",user__isnull=False,claimed_at__isnull=False,approved_at__isnull=False,revoked_at__isnull=True)|models.Q(state="revoked",revoked_at__isnull=False)),name="portal_grant_state")
        ]

class MaintenanceRequest(models.Model):
    grant = models.ForeignKey(AccessGrant,on_delete=models.PROTECT,related_name="maintenance_requests")
    lease = models.ForeignKey("leases.Lease",on_delete=models.PROTECT,related_name="portal_requests")
    work = models.OneToOneField("operations.WorkItem",on_delete=models.PROTECT,related_name="portal_request")
    request_key = models.UUIDField(default=uuid.uuid4,unique=True,editable=False)
    title = models.CharField(max_length=150)
    description = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


class LinkRequest(models.Model):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT, related_name="portal_link_requests")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="portal_link_requests")
    message = models.CharField(max_length=500, blank=True)
    state = models.CharField(max_length=10, choices=[("pending","En attente"),("approved","Acceptée"),("rejected","Refusée")], default="pending")
    grant = models.ForeignKey(AccessGrant, on_delete=models.PROTECT, null=True, blank=True, related_name="link_requests")
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["organization","user"], condition=models.Q(state="pending"), name="portal_one_pending_request"),
            models.CheckConstraint(condition=(models.Q(state="pending",grant__isnull=True,reviewed_at__isnull=True)|models.Q(state="approved",grant__isnull=False,reviewed_at__isnull=False)|models.Q(state="rejected",grant__isnull=True,reviewed_at__isnull=False)), name="portal_request_state"),
        ]
