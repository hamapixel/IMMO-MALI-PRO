from datetime import timedelta
from uuid import UUID
from django.db import transaction, IntegrityError
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError, PermissionDenied, NotFound
from organizations.models import Organization
from organizations.services import audit
from platformops.models import Plan
from platformops.entitlements import allowed_permissions
from clientportal.views import lock_grant
from rentals.models import RentDue
from .models import PaymentIntent

def request_key(raw):
    try:
        return UUID(str(raw))
    except (ValueError, TypeError, AttributeError):
        raise ValidationError("Clé de requête UUID obligatoire.")

def prepare_locked(org, payer, purpose, target, amount, key):
    now = timezone.now()
    old = PaymentIntent.objects.filter(payer=payer,request_key=key).first()
    if old:
        if (old.organization_id,old.purpose,old.target)!=(org.pk,purpose,target):
            raise ValidationError("Cette clé a déjà été utilisée pour une autre demande.")
        if old.state=="draft" and old.expires_at<=now:
            old.state="expired"
            old.save(update_fields=["state"])
        return old
    if amount<=0:
        raise ValidationError("Aucun montant à régler.")
    scope=PaymentIntent.objects.filter(organization=org,purpose=purpose,target=target,state="draft")
    scope.filter(expires_at__lte=now).update(state="expired")
    if scope.exists():
        raise ValidationError("Une intention est déjà préparée pour cette échéance.")
    try:
        with transaction.atomic():
            intent=PaymentIntent.objects.create(organization=org,payer=payer,purpose=purpose,target=target,beneficiary="platform" if purpose=="subscription" else "organization",amount_xof=amount,request_key=key,expires_at=now+timedelta(minutes=30))
    except IntegrityError:
        raise ValidationError("Une demande de paiement existe déjà. Actualisez la page.")
    audit(org,payer,"payment.intent_created",intent.pk,{"purpose":purpose,"amount_xof":amount,"state":"draft"})
    return intent

@transaction.atomic
def prepare_subscription(request, org_id, plan_id, billing, key):
    org=Organization.objects.select_for_update().filter(pk=org_id,founder=request.user,active=True).first()
    if not org or not request.user.is_active:
        raise NotFound()
    plan=Plan.objects.filter(pk=plan_id,published=True,active=True,pricing_kind="paid").first()
    if not plan or billing not in ("monthly","annual"):
        raise ValidationError("Formule ou périodicité indisponible.")
    amount=plan.monthly_xof if billing=="monthly" else plan.annual_xof
    if not amount:
        raise ValidationError("Tarif indisponible.")
    return prepare_locked(org,request.user,"subscription",f"{plan.pk}:{billing}",amount,request_key(key))

@transaction.atomic
def prepare_rent(request,grant_id,due_id,key):
    grant=lock_grant(request,grant_id,"tenant")
    org=grant.client.organization
    if "tenant.view" not in allowed_permissions(org):
        raise PermissionDenied("Module locatif indisponible.")
    due=RentDue.objects.filter(pk=due_id,lease__organization=org,lease__tenant=grant.client,lease__status="active").first()
    if not due:
        raise NotFound()
    paid=due.operations.filter(voided_at__isnull=True).aggregate(total=Sum("amount"))["total"] or 0
    return prepare_locked(org,request.user,"rent",str(due.pk),due.amount-paid,request_key(key))
