from django.utils import timezone
from rest_framework.exceptions import ValidationError

MODULES = {"property":"Patrimoine immobilier","rental":"Locataires, baux et loyers","land":"Foncier et ventes","finance":"Caisse, dépenses et reversements","reports":"Rapports financiers","listings":"Annonces immobilières","prospects":"Prospection et visites","maintenance":"Maintenance et travaux"}
PREFIXES = {"property":["property."],"rental":["tenant.","lease.","rent.","receipt."],"land":["land."],"finance":["cash.","expense.","payout.","remittance."],"reports":["report."],"listings":["listing."],"prospects":["visit.","prospect."],"maintenance":["maintenance."]}
LIMIT_FIELDS = ["max_agencies","max_agents","max_properties","max_listings"]

def default_modules():
    return list(MODULES)

def plan_for(org):
    from .models import Subscription
    # P05: apply assigned commercial restrictions once the period starts.
    # Expiry/payment blocking is handled separately in P20; expiry never widens access.
    sub = Subscription.objects.select_related("plan").filter(organization=org, starts_on__lte=timezone.localdate()).first()
    return sub.plan if sub else None

def allowed_permissions(org):
    from organizations.catalog import CATALOG
    plan = plan_for(org)
    if plan is None:
        return set(CATALOG)
    prefixes = tuple(prefix for module in plan.modules for prefix in PREFIXES.get(module, []))
    return {code for code in CATALOG if code.startswith(prefixes)}

def used_seats(org, exclude_invitation=None):
    members = org.memberships.filter(active=True).exclude(user_id=org.founder_id).count()
    invitations = org.invitations.filter(used_at__isnull=True,revoked_at__isnull=True,expires_at__gt=timezone.now())
    if exclude_invitation is not None:
        invitations = invitations.exclude(pk=exclude_invitation)
    return members + invitations.count()

def ensure_seat(org, exclude_invitation=None):
    # Caller must hold organization row lock for all seat mutations.
    plan = plan_for(org)
    if plan and plan.max_agents is not None and used_seats(org, exclude_invitation) >= plan.max_agents:
        raise ValidationError({"detail":"Limite de collaborateurs atteinte pour votre formule."})
