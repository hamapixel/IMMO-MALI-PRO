from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError, NotFound
from .models import PaymentIntent, SandboxCheckout
from . import saspay
from organizations.services import audit
from organizations.models import Organization

def owned(request,intent_id):
    intent=PaymentIntent.objects.filter(pk=intent_id,payer=request.user,organization__founder=request.user,organization__active=True,purpose="subscription",beneficiary="platform").first()
    if not intent: raise NotFound()
    return intent

def start(request,intent_id):
    intent=owned(request,intent_id)
    if not saspay.enabled(): raise saspay.ProviderUnavailable()
    with transaction.atomic():
        Organization.objects.select_for_update().get(pk=intent.organization_id)
        intent=PaymentIntent.objects.select_for_update().get(pk=intent.pk)
        existing=SandboxCheckout.objects.filter(intent=intent).first()
        if existing: return existing
        if intent.state!="draft" or intent.expires_at<=timezone.now():
            raise ValidationError("Intention expirée ou annulée.")
        if not intent.payer.email:
            raise ValidationError("Renseignez une adresse e-mail avant de préparer le paiement.")
        checkout=SandboxCheckout.objects.create(intent=intent)
    # Never retry an ambiguous create automatically: the provider may have accepted it.
    try:
        token,url=saspay.create_invoice(intent)
        with transaction.atomic():
            checkout=SandboxCheckout.objects.select_for_update().get(pk=checkout.pk)
            checkout.token=token;checkout.checkout_url=url;checkout.state="pending"
            checkout.save(update_fields=["token","checkout_url","state"])
            audit(intent.organization,request.user,"payment.sandbox_created",intent.pk)
    except Exception:
        SandboxCheckout.objects.filter(pk=checkout.pk,state="creating").update(state="unknown")
        raise saspay.ProviderUnavailable("Création incertaine : rapprochement manuel nécessaire.") from None
    return checkout

def reconcile(checkout):
    if checkout.state in ("completed","cancelled","failed"):
        return checkout
    if not checkout.token:
        raise ValidationError("Aucune référence prestataire disponible.")
    status=saspay.confirm_invoice(checkout.token,checkout.intent)
    with transaction.atomic():
        current=SandboxCheckout.objects.select_for_update().select_related("intent").get(pk=checkout.pk)
        # A verified terminal status cannot regress on delayed responses.
        if current.state not in ("completed","cancelled","failed"):
            previous=current.state
            current.state=status
            current.checked_at=timezone.now()
            current.save(update_fields=["state","checked_at"])
            if previous!=status:
                audit(current.intent.organization,current.intent.payer,"payment.sandbox_status",current.intent_id,{"state":status})
        return current

def refresh(request,intent_id):
    intent=owned(request,intent_id)
    checkout=SandboxCheckout.objects.filter(intent=intent).first()
    if not checkout: raise NotFound()
    return reconcile(checkout)
