from rest_framework.exceptions import ValidationError
from platformops.entitlements import plan_for
from properties.services import usage as property_usage
from .models import Client,Mandate,ClientDocument

def usage(org):
    return {**property_usage(org),"max_clients":Client.objects.filter(organization=org).count(),
            "max_contracts":Mandate.objects.filter(organization=org).count(),
            "max_documents":ClientDocument.objects.filter(client__organization=org).count()}

def ensure_capacity(org,key):
    # Caller holds organization row lock, also used during subscription assignment.
    plan=plan_for(org)
    if plan and getattr(plan,key) is not None and usage(org)[key]>=getattr(plan,key):
        raise ValidationError({"detail":"Capacité de votre abonnement atteinte."})
