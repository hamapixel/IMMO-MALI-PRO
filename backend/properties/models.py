import uuid
from django.db import models

class Branch(models.Model):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT, related_name="branches")
    name = models.CharField(max_length=150)
    city = models.CharField(max_length=100, blank=True)
    address = models.CharField(max_length=250, blank=True)
    is_main = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    members = models.ManyToManyField('organizations.Membership', blank=True, related_name='assigned_branches')
    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization","name"], name="property_branch_name_unique"), models.UniqueConstraint(fields=["organization"], condition=models.Q(is_main=True), name="property_one_main_branch")]

class Property(models.Model):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT, related_name="properties")
    branch = models.ForeignKey("Branch", on_delete=models.PROTECT, related_name="properties")
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=150)
    kind = models.CharField(max_length=16, choices=[["villa","Villa"],["house","Maison"],["building","Immeuble"],["compound","Concession"],["apartment","Appartement"],["room","Chambre"],["shop","Boutique"],["warehouse","Magasin"],["office","Bureau"]])
    status = models.CharField(max_length=16, choices=[["available","Disponible"],["occupied","Occupé"],["maintenance","En travaux"],["inactive","Indisponible"],["sale_locked","Sous contrat de vente"],["sold","Vendu"]], default="available")
    rent_xof = models.PositiveBigIntegerField(default=0)
    sale_xof = models.PositiveBigIntegerField(default=0)
    area_m2 = models.PositiveIntegerField(null=True, blank=True)
    description = models.TextField(blank=True)
    bedrooms = models.PositiveSmallIntegerField(null=True, blank=True)
    living_rooms = models.PositiveSmallIntegerField(null=True, blank=True)
    bathroom_location = models.CharField(max_length=12, choices=[("","Non renseignée"),("inside","Intérieure"),("outside","Extérieure"),("none","Sans douche")], default="", blank=True)
    bathroom_access = models.CharField(max_length=12, choices=[("","Non renseigné"),("private","Privée"),("shared","Commune")], default="", blank=True)
    region = models.CharField(max_length=100)
    city = models.CharField(max_length=100)
    commune = models.CharField(max_length=100, blank=True)
    district = models.CharField(max_length=100, blank=True)
    landmark = models.CharField(max_length=200, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    container = models.BooleanField(default=False)
    members = models.ManyToManyField('organizations.Membership', blank=True, related_name='assigned_properties')
    created_at = models.DateTimeField(auto_now_add=True)

class Unit(models.Model):
    property = models.ForeignKey("Property", on_delete=models.PROTECT, related_name="units")
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=150)
    kind = models.CharField(max_length=16, choices=[["villa","Villa"],["house","Maison"],["building","Immeuble"],["compound","Concession"],["apartment","Appartement"],["room","Chambre"],["shop","Boutique"],["warehouse","Magasin"],["office","Bureau"]])
    status = models.CharField(max_length=16, choices=[["available","Disponible"],["occupied","Occupé"],["maintenance","En travaux"],["inactive","Indisponible"],["sale_locked","Sous contrat de vente"],["sold","Vendu"]], default="available")
    rent_xof = models.PositiveBigIntegerField(default=0)
    sale_xof = models.PositiveBigIntegerField(default=0)
    area_m2 = models.PositiveIntegerField(null=True, blank=True)
    description = models.TextField(blank=True)
    bedrooms = models.PositiveSmallIntegerField(null=True, blank=True)
    living_rooms = models.PositiveSmallIntegerField(null=True, blank=True)
    bathroom_location = models.CharField(max_length=12, choices=[("","Non renseignée"),("inside","Intérieure"),("outside","Extérieure"),("none","Sans douche")], default="", blank=True)
    bathroom_access = models.CharField(max_length=12, choices=[("","Non renseigné"),("private","Privée"),("shared","Commune")], default="", blank=True)

class Photo(models.Model):
    property = models.ForeignKey("Property", on_delete=models.PROTECT, related_name="photos")
    data = models.BinaryField(editable=False)
    mime = models.CharField(max_length=20)
    size = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
