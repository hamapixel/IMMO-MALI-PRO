from rest_framework.exceptions import ValidationError
from platformops.entitlements import require_capacity_plan
from properties.services import usage as property_usage
from .models import Client,Mandate,ClientDocument

def usage(org):
    from leases.models import Lease, ContractTemplate
    from land.models import Parcel, LandDocument
    from sales.models import Sale
    from operations.models import Evidence
    from marketplace.models import Listing
    parcels=Parcel.objects.filter(organization=org)
    leases=Lease.objects.filter(organization=org).count()
    return {**property_usage(org),"max_listings":Listing.objects.filter(organization=org).exclude(state="archived").count(),"max_leases":leases,"max_templates":ContractTemplate.objects.filter(organization=org).count(),"max_clients":Client.objects.filter(organization=org).count(),
            "max_contracts":Mandate.objects.filter(organization=org).count()+leases+Sale.objects.filter(organization=org).count(),
            "max_parcels":parcels.filter(series__isnull=True).count(),"max_lots":parcels.filter(series__isnull=False).count(),
            "max_documents":ClientDocument.objects.filter(client__organization=org).count()+LandDocument.objects.filter(parcel__organization=org).count()+Evidence.objects.filter(work__organization=org).count()}

def ensure_capacity(org,key):
    # Caller holds organization row lock, also used during subscription assignment.
    plan=require_capacity_plan(org)
    if plan and getattr(plan,key) is not None and usage(org)[key]>=getattr(plan,key):
        raise ValidationError({"detail":"Capacité de votre abonnement atteinte."})
