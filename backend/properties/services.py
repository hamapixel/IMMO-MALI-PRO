from rest_framework.exceptions import ValidationError
from platformops.entitlements import require_capacity_plan
from .models import Branch, Property, Unit

def usage(org):
    return {"max_agencies":Branch.objects.filter(organization=org,active=True).count(),
        "max_properties":Property.objects.filter(organization=org).count()+Unit.objects.filter(property__organization=org).count()}

def ensure_capacity(org,key):
    # Caller holds the same organization lock used by plan assignment.
    plan=require_capacity_plan(org)
    limit=getattr(plan,key) if plan else None
    if limit is not None and usage(org)[key]>=limit:
        raise ValidationError({"detail":"Capacité de votre abonnement atteinte."})
