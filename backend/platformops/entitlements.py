from django.utils import timezone
from rest_framework.exceptions import ValidationError

MODULES = {"property":"Patrimoine immobilier","rental":"Locataires, baux et loyers","land":"Foncier et ventes","finance":"Caisse, dépenses et reversements","reports":"Rapports financiers","listings":"Annonces immobilières","prospects":"Prospection et visites","maintenance":"Maintenance et travaux","social_housing":"Logements sociaux (à venir)","rent_to_own":"Location-vente (à venir)","offline":"Synchronisation métier (à venir)"}
PREFIXES = {"property":["property."],"rental":["tenant.","lease.","rent.","receipt."],"land":["land."],"finance":["cash.","expense.","payout.","remittance."],"reports":["report."],"listings":["listing."],"prospects":["visit.","prospect.","task."],"maintenance":["maintenance."]}
LIMIT_FIELDS = ["max_agencies","max_agents","max_properties","max_listings","max_roles","max_parcels","max_lots","max_clients","max_contracts","max_templates","max_documents","max_leases","max_social_housing","max_rent_to_own"]

def default_modules():
    return [key for key in MODULES if key not in ("social_housing","rent_to_own","offline")]

def plan_for(org):
    from .models import Plan, Subscription
    today = timezone.localdate()
    sub = Subscription.objects.select_related("plan").filter(organization=org, starts_on__lte=today, ends_on__gte=today).first()
    if sub:
        return sub.plan
    # A published free plan is the commercial fallback, never a paid plan.
    return Plan.objects.filter(active=True, published=True, pricing_kind="free").order_by("pk").first()

def requires_plan(org):
    from .models import Plan, Subscription
    # Preserve legacy, unconfigured installations; a configured commercial
    # catalog or an existing assignment must never imply unlimited access.
    return Subscription.objects.filter(organization=org).exists() or Plan.objects.filter(active=True, published=True).exists()

def require_capacity_plan(org):
    plan = plan_for(org)
    if plan is None and requires_plan(org):
        raise ValidationError({"detail":"Aucune formule active. Consultez votre abonnement."})
    return plan

def capacity_issues(org, plan):
    from clients.services import usage
    counts = {**usage(org), "max_agents": used_seats(org), "max_roles": org.roles.count()}
    return [key for key, count in counts.items() if getattr(plan, key, None) is not None and count > getattr(plan, key)]

def validate_plan_capacity(org, plan):
    if capacity_issues(org, plan):
        raise ValidationError({"detail":"Cette formule ne couvre pas les capacités déjà utilisées. Réduisez les éléments actifs concernés ou choisissez une formule adaptée avant de payer."})

def allowed_permissions(org):
    from organizations.catalog import CATALOG
    plan = plan_for(org)
    if plan is None:
        return set() if requires_plan(org) else set(CATALOG)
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
    plan = require_capacity_plan(org)
    if plan and plan.max_agents is not None and used_seats(org, exclude_invitation) >= plan.max_agents:
        raise ValidationError({"detail":"Limite de collaborateurs atteinte pour votre formule."})

def ensure_role(org):
    plan = require_capacity_plan(org)
    if plan and plan.max_roles is not None and org.roles.count() >= plan.max_roles:
        raise ValidationError({"detail":"Limite de rôles atteinte pour votre formule."})
