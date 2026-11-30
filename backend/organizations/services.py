from django.db import transaction
from .catalog import CATALOG, PRESETS
from .models import Organization, Membership, Role, Permission, AuditLog


def audit(org, actor, action, target="", details=None):
    AuditLog.objects.create(organization=org, actor=actor, action=action, target=str(target), details=details or {})


@transaction.atomic
def provision_organization(user):
    if user.is_superuser or user.account_type not in ("agency", "owner"):
        return None
    org, created = Organization.objects.get_or_create(
        founder=user, defaults={"kind": user.account_type, "name": user.display_name or user.get_full_name() or user.username}
    )
    if created:
        Membership.objects.create(organization=org, user=user)
        from properties.models import Branch
        Branch.objects.create(organization=org, name="Siège principal", is_main=True)
        for name, codes in PRESETS.items():
            role = Role.objects.create(organization=org, name=name)
            role.permissions.set(Permission.objects.filter(code__in=codes))
        audit(org, user, "organization.created", org.pk)
    return org


def permission_codes(membership):
    if not membership.active or not membership.organization.active or not membership.user.is_active:
        return set()
    from platformops.entitlements import allowed_permissions
    allowed = allowed_permissions(membership.organization)
    if membership.organization.founder_id == membership.user_id:
        return allowed | {"employee.manage", "role.manage", "audit.view"}
    # Defensive organization filter even if an inconsistent M2M row exists.
    return set(Permission.objects.filter(role__organization=membership.organization, role__membership=membership).values_list("code", flat=True)) & allowed


def has_permission(membership, code):
    return code in permission_codes(membership)
