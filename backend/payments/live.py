"""Real checkout, isolated from sandbox. Disabled unless explicitly configured."""
import json
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from uuid import UUID
from urllib.parse import urlsplit
from urllib.request import Request, build_opener
from urllib.error import URLError

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import NotFound, ValidationError

from organizations.models import Organization
from organizations.services import audit
from platformops.models import Plan, Subscription
from platformops.entitlements import validate_plan_capacity, capacity_issues
from .models import LiveSubscriptionCheckout
from .coverage import coverage
from .services import request_key
from .saspay import NoRedirect, ProviderUnavailable, unwrap_response

BASE = "https://api.saspay.me/api/v1/checkout-sessions/"
OPEN = ("creating", "unknown", "pending", "review")


def configured():
    try:
        origin = urlsplit(settings.SASPAY_PUBLIC_ORIGIN)
        UUID(settings.SASPAY_MERCHANT_ID)
        return bool(settings.SASPAY_LIVE_ENABLED and not settings.DEBUG and settings.SASPAY_LIVE_KEY.startswith("sk_live_") and origin.scheme == "https" and origin.hostname and not origin.username and not origin.password and not origin.query and not origin.fragment and origin.path in ("", "/"))
    except (ValueError, AttributeError):
        return False


def provider(path="", payload=None):
    if not configured():
        raise ProviderUnavailable("Paiement réel SasPay indisponible.")
    req = Request(BASE + path, data=json.dumps(payload).encode() if payload is not None else None,
                  headers={"Authorization": "Bearer " + settings.SASPAY_LIVE_KEY, "Accept": "application/json", "Content-Type": "application/json"},
                  method="POST" if payload is not None else "GET")
    try:
        with build_opener(NoRedirect()).open(req, timeout=10) as response:
            raw = response.read(262145)
        if len(raw) > 262144:
            raise ValueError()
        value = json.loads(raw)
        return unwrap_response(value)
    except (URLError, OSError, ValueError):
        raise ProviderUnavailable("Confirmation SasPay indisponible.") from None


def verify(data, payment):
    try:
        ident = UUID(str(data["id"]))
        if payment.provider_id and ident != payment.provider_id:
            raise ValueError()
        if UUID(str(data["merchant"])) != UUID(settings.SASPAY_MERCHANT_ID):
            raise ValueError()
        if data["currency"] != "XOF" or Decimal(str(data["amount"])) != Decimal(payment.amount_xof):
            raise ValueError()
        if data["metadata"]["intent_id"] != str(payment.pk):
            raise ValueError()
        return ident
    except (KeyError, TypeError, ValueError, InvalidOperation):
        raise ProviderUnavailable("Réponse SasPay incohérente.") from None


def snapshot(sub):
    return {} if sub is None else {"plan_id": sub.plan_id, "billing": sub.billing, "starts_on": sub.starts_on.isoformat(), "ends_on": sub.ends_on.isoformat(), "paid_periods": sub.paid_periods}


def legacy_untracked(sub, today):
    return bool(sub and sub.paid_periods is None and sub.starts_on <= today <= sub.ends_on
                and sub.plan.pricing_kind == "paid"
                and LiveSubscriptionCheckout.objects.filter(organization_id=sub.organization_id, state="completed").exists())


def data(p):
    return {"id": str(p.pk), "organization_id": str(p.organization_id), "plan_id": p.plan_id, "plan_name": p.plan.name,
            "billing": p.billing, "amount_xof": p.amount_xof, "state": p.state, "created_at": p.created_at,
            "checkout_url": p.checkout_url if p.state == "pending" else None, "accounting_applied": p.state == "completed" and p.applied_at is not None}


def create(request, org_id, plan_id, billing, key):
    if not configured():
        raise ProviderUnavailable("Paiement réel SasPay indisponible.")
    if type(plan_id) is not int or billing not in ("monthly", "annual"):
        raise ValidationError("Formule ou périodicité invalide.")
    key = request_key(key)
    # When a customer chooses another offer, verify the previous checkout
    # before rejecting the new choice. Never guess whether a payment expired.
    # Provider I/O stays outside the organization lock.
    previous_key = LiveSubscriptionCheckout.objects.filter(payer=request.user, request_key=key).exists()
    if not previous_key:
        pending = LiveSubscriptionCheckout.objects.select_related("plan", "payer").filter(
            organization_id=org_id, organization__founder=request.user, organization__active=True,
            payer=request.user, state="pending", provider_id__isnull=False,
        ).first()
        if pending and (pending.plan_id != plan_id or pending.billing != billing):
            resolved = reconcile(pending)
            if resolved.state == "completed":
                raise ValidationError("Votre paiement précédent vient d’être confirmé. Actualisez votre abonnement avant de choisir une autre formule.")
            if resolved.state != "cancelled":
                raise ValidationError("Le paiement précédent est encore en cours ou doit être vérifié. Consultez votre historique avant de changer de formule.")
    with transaction.atomic():
        org = Organization.objects.select_for_update().filter(pk=org_id, founder=request.user, active=True).first()
        if not org:
            raise NotFound()
        previous = LiveSubscriptionCheckout.objects.filter(payer=request.user, request_key=key).first()
        if previous:
            if (previous.organization_id, previous.plan_id, previous.billing) != (org.pk, plan_id, billing):
                raise ValidationError("Clé de paiement déjà utilisée.")
            return previous
        open_payment = LiveSubscriptionCheckout.objects.filter(organization=org, state__in=OPEN).first()
        if open_payment:
            if open_payment.plan_id == plan_id and open_payment.billing == billing and open_payment.payer_id == request.user.pk:
                return open_payment
            raise ValidationError("Un paiement est déjà en cours. Consultez votre historique ou contactez BTDIGIT.")
        plan = Plan.objects.filter(pk=plan_id, active=True, published=True, pricing_kind="paid").first()
        amount = (plan.monthly_xof if billing == "monthly" else plan.annual_xof) if plan else None
        if not amount or not request.user.email:
            raise ValidationError("Formule, tarif ou adresse e-mail indisponible.")
        validate_plan_capacity(org, plan)
        sub = Subscription.objects.select_for_update().select_related("plan").filter(organization=org).first()
        if sub and sub.ends_on >= timezone.localdate() and sub.starts_on > timezone.localdate():
            raise ValidationError("Un abonnement futur est déjà programmé. Contactez BTDIGIT.")
        if legacy_untracked(sub, timezone.localdate()):
            raise ValidationError("La valeur restante de votre ancien abonnement doit être vérifiée par BTDIGIT avant tout nouveau paiement.")
        # Preserve the quote and the paid coverage; future tariff edits cannot
        # change the value already paid or the new amount quoted.
        p = LiveSubscriptionCheckout.objects.create(organization=org, payer=request.user, plan=plan, billing=billing, amount_xof=amount, request_key=key, baseline=snapshot(sub))
        audit(org, request.user, "payment.live_created", p.pk, {"plan": plan.pk, "billing": billing, "amount_xof": amount})
    # No automatic retry of an ambiguous POST (provider does not support idempotency keys).
    try:
        result = provider(payload={"amount": f"{p.amount_xof}.00", "currency": "XOF", "country": "ML",
                                   "description": "IMMO MALI - " + p.plan.name,
                                   "customer_email": p.payer.email, "customer_name": p.payer.display_name or p.organization.name,
                                   "return_url": settings.SASPAY_PUBLIC_ORIGIN.rstrip("/") + "/?payment_return=" + str(p.pk),
                                   "metadata": {"intent_id": str(p.pk)}, "fee_charge_mode": "DEDUCTED",
                                   "expires_at": (timezone.now() + timedelta(minutes=30)).isoformat()})
        ident = verify(result, p)
        url = result["checkout_url"]
        u = urlsplit(url)
        if u.scheme != "https" or u.netloc != "pay.saspay.me" or not u.path.startswith("/checkout/") or u.query or u.fragment or len(url) > 300 or result.get("status") != "PENDING":
            raise ValueError()
        LiveSubscriptionCheckout.objects.filter(pk=p.pk, state="creating").update(provider_id=ident, checkout_url=url, state="pending")
    except Exception:
        LiveSubscriptionCheckout.objects.filter(pk=p.pk, state="creating").update(state="unknown")
        raise ProviderUnavailable("Création incertaine. Contactez BTDIGIT sans recommencer un paiement.") from None
    p.refresh_from_db()
    return p


def reconcile(p):
    if p.state != "pending" or not p.provider_id or not configured():
        return p
    # Status and full detail are independent checks. The lightweight status
    # response does not carry the merchant, amount or intent metadata.
    current_status = provider(str(p.provider_id) + "/status/")
    try:
        if UUID(str(current_status["id"])) != p.provider_id:
            raise ValueError()
    except (KeyError, ValueError, TypeError):
        raise ProviderUnavailable("Statut SasPay incohérent.") from None
    result = provider(str(p.provider_id) + "/")
    verify(result, p)
    status = result.get("status")
    if current_status.get("status") != status:
        raise ProviderUnavailable("Statuts SasPay discordants. Nouvelle vérification nécessaire.")
    txn = None
    if status == "PAID":
        try:
            txn = UUID(str(result["transaction"]))
            if current_status.get("transaction_status") != "SUCCESS" or UUID(str(current_status["transaction_id"])) != txn:
                raise ValueError()
            paid_at = parse_datetime(result["paid_at"])
            if not paid_at or timezone.is_naive(paid_at) or paid_at > timezone.now() + timedelta(minutes=5) or paid_at < p.created_at - timedelta(minutes=5):
                raise ValueError()
        except (KeyError, TypeError, ValueError):
            raise ProviderUnavailable("Transaction payée non vérifiable.") from None
    elif status not in ("PENDING", "FAILED", "CANCELLED", "EXPIRED"):
        raise ProviderUnavailable("Statut SasPay non reconnu.")
    with transaction.atomic():
        org = Organization.objects.select_for_update().get(pk=p.organization_id)
        current = LiveSubscriptionCheckout.objects.select_for_update().select_related("plan", "payer").get(pk=p.pk)
        if current.state != "pending":
            return current
        current.checked_at = timezone.now()
        if status in ("CANCELLED", "EXPIRED", "FAILED"):
            current.state = "cancelled"
        elif status == "PAID":
            sub = Subscription.objects.select_for_update().select_related("plan").filter(organization=org).first()
            baseline = current.baseline
            if baseline and "billing" not in baseline:
                baseline = {**baseline, "billing": ""}
            legacy_quote = bool(baseline and "paid_periods" not in baseline)
            if legacy_quote:
                baseline = {**baseline, "paid_periods": None}
            today = timezone.localdate()
            policy_changed = bool(legacy_quote and sub and sub.starts_on <= today <= sub.ends_on
                                  and sub.plan.pricing_kind == "paid" and sub.plan_id != current.plan_id)
            # Old quotes promised a different conversion rule. Send them to
            # review rather than silently changing an already accepted offer.
            # Never overwrite a concurrently changed subscription or grant access to an inactive tenant.
            if not org.active or not current.payer.is_active or org.founder_id != current.payer_id or not current.plan.active or snapshot(sub) != baseline or policy_changed or legacy_untracked(sub, today) or capacity_issues(org, current.plan) or LiveSubscriptionCheckout.objects.exclude(pk=current.pk).filter(transaction_id=txn).exists():
                current.state = "review"
                audit(org, current.payer, "payment.live_review", current.pk)
            else:
                start, end, paid_periods, credit, extra = coverage(sub, current.plan_id, current.billing, current.amount_xof, today)
                Subscription.objects.update_or_create(organization=org, defaults={"plan": current.plan, "billing": current.billing, "paid_periods": paid_periods, "starts_on": start, "ends_on": end})
                current.transaction_id = txn
                current.state = "completed"
                current.applied_at = timezone.now()
                audit(org, current.payer, "subscription.assigned", current.pk, {"source": "saspay", "plan": current.plan.name, "billing": current.billing, "ends_on": end.isoformat(), "converted_credit_xof": credit, "converted_days": extra})
        current.save(update_fields=["state", "checked_at", "transaction_id", "applied_at"])
        return current


def owned(request, payment_id):
    p = LiveSubscriptionCheckout.objects.select_related("plan", "payer").filter(pk=payment_id, payer=request.user, organization__founder=request.user, organization__active=True).first()
    if not p:
        raise NotFound()
    return p
