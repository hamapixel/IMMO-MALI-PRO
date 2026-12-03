from datetime import timedelta
from celery import shared_task
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from organizations.models import Organization
from clientportal.models import AccessGrant
from rentals.models import RentDue
from leases.models import Lease
from sales.models import Sale
from sales.services import schedule, totals
from platformops.models import Subscription
from platformops.entitlements import allowed_permissions
from .services import emit, owner_notice

def money(n):
    return f"{n:,}".replace(",", " ")+" FCFA"

def payment_stage(days):
    if days in (7,3,1,0):
        return str(days), "Échéance aujourd’hui" if days==0 else f"Échéance dans {days} jour(s)"
    if days<0:
        return "late", "Échéance en retard"
    return None

@transaction.atomic
def remind_organization(org_id,today):
    org=Organization.objects.select_for_update().filter(pk=org_id,active=True,founder__is_active=True).first()
    if not org: return
    grants={g.client_id:g for g in AccessGrant.objects.filter(client__organization=org,client__active=True,state="active",user__is_active=True).select_related("client")}
    perms=allowed_permissions(org)
    sub=Subscription.objects.filter(organization=org).select_related("plan").first()
    if sub:
        days=(sub.ends_on-today).days
        if days in (7,3,1,0) or days<0:
            stage="late" if days<0 else str(days)
            owner_notice(org,f"subscription-reminder:{sub.pk}:{sub.ends_on}:{stage}","subscription","Abonnement expiré" if days<0 else "Renouvellement de votre abonnement",f"Votre formule {sub.plan.name} arrive à échéance le {sub.ends_on:%d/%m/%Y}. Consultez Mon abonnement.")
    if "tenant.view" in perms:
        for due in RentDue.objects.filter(lease__organization=org,lease__status="active",lease__tenant_id__in=grants,due_on__lte=today+timedelta(days=7)).select_related("lease").iterator(chunk_size=200):
            g=grants[due.lease.tenant_id]
            if not g.client.is_tenant: continue
            stage=payment_stage((due.due_on-today).days)
            if not stage: continue
            paid=due.operations.filter(voided_at__isnull=True).aggregate(n=Sum("amount"))["n"] or 0
            remaining=due.amount-paid
            if remaining>0:
                emit(org,g.user_id,f"rent-reminder:{due.pk}:{stage[0]}","payment",stage[1],f"Loyer du {due.period:%m/%Y} : reste à régler {money(remaining)} au bureau. Échéance le {due.due_on:%d/%m/%Y}.",g)
        for lease in Lease.objects.filter(organization=org,status="active",tenant_id__in=grants,ends_on__gte=today,ends_on__lte=today+timedelta(days=30)).iterator(chunk_size=200):
            days=(lease.ends_on-today).days
            g=grants[lease.tenant_id]
            if days in (30,15,7,0) and g.client.is_tenant:
                emit(org,g.user_id,f"lease-reminder:{lease.pk}:{lease.ends_on}:{days}","account","Expiration du bail",f"Votre bail arrive à échéance le {lease.ends_on:%d/%m/%Y}. Contactez votre agence.",g)
    if "land.view" in perms:
        for sale in Sale.objects.filter(organization=org,state="active",buyer_id__in=grants).iterator(chunk_size=200):
            g=grants[sale.buyer_id]
            if not g.client.is_buyer: continue
            for row in schedule(sale,totals(sale)["paid"]):
                stage=payment_stage((row["due_on"]-today).days)
                if stage and row["remaining"]>0:
                    emit(org,g.user_id,f"sale-reminder:{sale.pk}:{row['number']}:{stage[0]}","payment","Vente — "+stage[1],f"Échéance du {row['due_on']:%d/%m/%Y} : reste à régler {money(row['remaining'])} au bureau.",g)

@shared_task(ignore_result=True)
def send_reminders():
    today=timezone.localdate()
    for pk in Organization.objects.filter(active=True).values_list("pk",flat=True).iterator(chunk_size=200):
        remind_organization(pk,today)

@shared_task(ignore_result=True)
def dispatch_push():
    from .push import dispatch
    dispatch()
