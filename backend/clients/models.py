import uuid
from django.db import models

class Client(models.Model):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT, related_name="clients")
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    kind = models.CharField(max_length=12, choices=[("person","Particulier"),("company","Entreprise")], default="person")
    first_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    company_name = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=24, blank=True)
    whatsapp = models.CharField(max_length=24, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=250, blank=True)
    birth_date = models.DateField(null=True, blank=True)
    identity_kind = models.CharField(max_length=50, blank=True)
    identity_number = models.CharField(max_length=100, blank=True)
    is_landlord = models.BooleanField(default=False)
    is_tenant = models.BooleanField(default=False)
    is_buyer = models.BooleanField(default=False)
    is_seller = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    members = models.ManyToManyField('organizations.Membership', blank=True, related_name='assigned_clients')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(is_landlord=True)|models.Q(is_tenant=True)|models.Q(is_buyer=True)|models.Q(is_seller=True),name="client_has_role")]

class Ownership(models.Model):
    client = models.ForeignKey("Client", on_delete=models.PROTECT, related_name="ownerships")
    property = models.ForeignKey("properties.Property", on_delete=models.PROTECT, related_name="ownerships")
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["client","property"],name="client_property_unique")]

class Mandate(models.Model):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT, related_name="mandates")
    ownership = models.ForeignKey("Ownership", on_delete=models.PROTECT, related_name="mandates")
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    starts_on = models.DateField()
    ends_on = models.DateField(null=True, blank=True)
    commission_kind = models.CharField(max_length=12, choices=[("percent","Pourcentage"),("fixed","Montant fixe")])
    commission_value = models.DecimalField(max_digits=14, decimal_places=2)
    terms = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=[("draft","Brouillon"),("active","Actif"),("ended","Terminé")], default="draft")
    closed_reason = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(ends_on__isnull=True)|models.Q(ends_on__gte=models.F("starts_on")),name="mandate_valid_dates"), models.CheckConstraint(condition=models.Q(commission_value__gte=0),name="mandate_nonnegative_commission"), models.CheckConstraint(condition=~models.Q(commission_kind="percent")|models.Q(commission_value__lte=100),name="mandate_percent_limit")]

class ClientDocument(models.Model):
    client = models.ForeignKey("Client", on_delete=models.PROTECT, related_name="documents")
    label = models.CharField(max_length=100)
    data = models.BinaryField(editable=False)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["client","sha256"],name="client_document_unique")]
