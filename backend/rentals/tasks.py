from celery import shared_task
from django.db import transaction
from organizations.models import Organization
from platformops.entitlements import allowed_permissions
from leases.models import Lease
from .services import generate

@shared_task(ignore_result=True)
def generate_monthly():
    # A single beat is recommended; row locks and unique periods make retries safe.
    for pk in Organization.objects.filter(active=True).values_list("pk",flat=True).iterator():
        with transaction.atomic():
            org=Organization.objects.select_for_update().filter(pk=pk,active=True).first()
            if not org or "rent.collect" not in allowed_permissions(org): continue
            for lease in Lease.objects.filter(organization=org,status__in=["active","ended"]).iterator():
                generate(lease)
