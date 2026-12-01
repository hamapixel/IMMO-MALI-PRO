from django.utils import timezone
from rest_framework.exceptions import ValidationError

MODULES = {"property":"Patrimoine immobilier","rental":"Locataires, baux et loyers","land":"Foncier et ventes","finance":"Caisse, dépenses et reversements","reports":"Rapports financiers","listings":"Annonces immobilières","prospects":"Prospection et visites","maintenance":"Maintenance et travaux","social_housing":"Logements sociaux (à venir)","rent_to_own":"Location-vente (à venir)","offline":"Synchronisation métier (à venir)"}
PREFIXES = {"property":["property."],"rental":["tenant.","lease.","rent.","receipt."],"land":["land."],"finance":["cash.","expense.","payout.","remittance."],"reports":["report."],"listings":["listing."],"prospects":["visit.","prospect.","task."],"maintenance":["maintenance."]}
LIMIT_FIELDS = ["max_agencies","max_agents","max_properties","max_listings","max_roles","max_parcels","max_lots","max_clients","max_contracts","max_templates","max_documents","max_leases","max_social_housing","max_rent_to_own"]

def default_modules():
    return [key for key in MODULES if key not in ("social_housing","rent_to_own","offline")]

def plan_for(org):
    from .models import Subscription
    # P05: assignment applies capabilities immediately, irrespective of administrative dates.
    # P20 will handle scheduled changes and expiry; dates must not bypass restrictions.
    sub = Subscription.objects.select_related("plan").filter(organization=org).first()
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

def ensure_role(org):
    plan = plan_for(org)
    if plan and plan.max_roles is not None and org.roles.count() >= plan.max_roles:
        raise ValidationError({"detail":"Limite de rôles atteinte pour votre formule."})
