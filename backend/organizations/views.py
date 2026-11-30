import hashlib
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError as APIValidationError

from .catalog import CATALOG
from .models import Organization, Membership, Role, Permission, Invitation, AuditLog
from .services import permission_codes, audit
from accounts.security import rate_allowed
from platformops.entitlements import ensure_seat, ensure_role


def require_member(request, org_id, owner=False, lock=False):
    query = Organization.objects
    if lock:
        query = query.select_for_update()
    # Check membership before locking arbitrary tenants.
    if not Membership.objects.filter(organization_id=org_id, user=request.user, active=True, organization__active=True).exists():
        raise NotFound()
    org = query.filter(pk=org_id, active=True).first()
    if not org:
        raise NotFound()
    member = Membership.objects.select_related("organization", "user").filter(organization=org, user=request.user, active=True).first()
    if not member:
        raise NotFound()
    if owner and org.founder_id != request.user.pk:
        raise PermissionDenied()
    return org, member


def organization_data(member):
    org = member.organization
    return {"id": str(org.pk), "name": org.name, "kind": org.kind, "is_owner": org.founder_id == member.user_id, "permissions": sorted(permission_codes(member))}


def role_data(role):
    return {"id": role.pk, "name": role.name, "permissions": sorted(role.permissions.values_list("code", flat=True))}


def member_data(member):
    return {"id": member.pk, "name": member.user.display_name or member.user.get_full_name() or "Compte", "email": member.user.email, "active": member.active, "is_owner": member.organization.founder_id == member.user_id, "role_ids": list(member.roles.filter(organization=member.organization).values_list("id", flat=True))}


def object_payload(request):
    data = request.data
    if not isinstance(data, dict):
        raise APIValidationError("Corps JSON invalide.")
    return data


def parse_roles(org, raw):
    if not isinstance(raw, list) or len(raw) > 30 or any(type(x) is not int or not 0 < x <= 9223372036854775807 for x in raw):
        raise APIValidationError("Rôles invalides.")
    roles = list(Role.objects.filter(organization=org, id__in=set(raw)))
    if len(roles) != len(set(raw)):
        raise APIValidationError("Rôles invalides.")
    return roles


def parse_role_payload(data):
    name = data.get("name")
    codes = data.get("permissions")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise APIValidationError("Nom de rôle invalide.")
    if not isinstance(codes, list) or len(codes) > len(CATALOG) or any(not isinstance(c, str) or c not in CATALOG for c in codes):
        raise APIValidationError("Permissions invalides.")
    return name.strip(), sorted(set(codes))


@never_cache
@api_view(["GET"])
def organizations(request):
    members = Membership.objects.filter(user=request.user, active=True, organization__active=True).select_related("organization", "user").order_by("organization__name")
    return Response([organization_data(m) for m in members])


@never_cache
@api_view(["GET"])
def detail(request, org_id):
    _, member = require_member(request, org_id)
    return Response(organization_data(member))


@never_cache
@api_view(["GET", "POST"])
def roles(request, org_id):
    if request.method == "GET":
        org, _ = require_member(request, org_id, owner=True)
        return Response({"roles": [role_data(r) for r in org.roles.order_by("name")], "catalog": CATALOG})
    with transaction.atomic():
        org, _ = require_member(request, org_id, owner=True, lock=True)
        name, codes = parse_role_payload(object_payload(request))
        if org.roles.filter(name__iexact=name).exists():
            raise APIValidationError("Ce rôle existe déjà.")
        ensure_role(org)
        role = Role.objects.create(organization=org, name=name)
        role.permissions.set(Permission.objects.filter(code__in=codes))
        audit(org, request.user, "role.created", role.pk, {"name": name, "permissions": codes})
        return Response(role_data(role), status=201)


@never_cache
@api_view(["PATCH"])
def update_role(request, org_id, role_id):
    with transaction.atomic():
        org, _ = require_member(request, org_id, owner=True, lock=True)
        role = org.roles.filter(pk=role_id).first()
        if not role:
            raise NotFound()
        name, codes = parse_role_payload(object_payload(request))
        if org.roles.exclude(pk=role_id).filter(name__iexact=name).exists():
            raise APIValidationError("Ce rôle existe déjà.")
        before = role_data(role)
        role.name = name
        role.save(update_fields=["name"])
        role.permissions.set(Permission.objects.filter(code__in=codes))
        audit(org, request.user, "role.updated", role.pk, {"before": before, "after": role_data(role)})
        return Response(role_data(role))


@never_cache
@api_view(["GET"])
def members(request, org_id):
    org, _ = require_member(request, org_id, owner=True)
    return Response([member_data(m) for m in org.memberships.select_related("user", "organization").order_by("id")])


@never_cache
@api_view(["PATCH"])
def update_member(request, org_id, member_id):
    with transaction.atomic():
        org, _ = require_member(request, org_id, owner=True, lock=True)
        member = org.memberships.select_related("user", "organization").filter(pk=member_id).first()
        if not member:
            raise NotFound()
        if member.user_id == org.founder_id:
            raise PermissionDenied("Le compte administrateur ne peut pas être suspendu ni modifié ici.")
        data = object_payload(request)
        active = data.get("active", member.active)
        if type(active) is not bool:
            raise APIValidationError("Statut invalide.")
        if active and not member.active:
            ensure_seat(org)
        before = member_data(member)
        if "role_ids" in data:
            member.roles.set(parse_roles(org, data["role_ids"]))
        member.active = active
        member.save(update_fields=["active"])
        audit(org, request.user, "membership.updated", member.pk, {"before": {"active": before["active"], "role_ids": before["role_ids"]}, "after": {"active": member.active, "role_ids": list(member.roles.values_list("id", flat=True))}})
        return Response(member_data(member))


@never_cache
@api_view(["GET", "POST"])
def invitations(request, org_id):
    if request.method == "GET":
        org, _ = require_member(request, org_id, owner=True)
        return Response([{"id": i.pk, "email": i.email, "expires_at": i.expires_at, "used": bool(i.used_at), "revoked": bool(i.revoked_at), "role_ids": list(i.roles.values_list("id", flat=True))} for i in org.invitations.order_by("-id")[:100]])
    with transaction.atomic():
        org, _ = require_member(request, org_id, owner=True, lock=True)
        if not rate_allowed(request, "org-invite", str(request.user.pk), limit=20, window=3600):
            return Response({"detail": "Trop de tentatives."}, status=429)
        data = object_payload(request)
        email = data.get("email")
        if not isinstance(email, str) or len(email) > 254:
            raise APIValidationError("Adresse e-mail invalide.")
        email = email.strip().lower()
        try:
            validate_email(email)
        except ValidationError:
            raise APIValidationError("Adresse e-mail invalide.")
        roles = parse_roles(org, data.get("role_ids", []))
        if not roles:
            raise APIValidationError("Choisissez au moins un rôle.")
        if org.memberships.filter(user__email__iexact=email).exists():
            raise APIValidationError("Ce compte appartient déjà à l'organisation.")
        now = timezone.now()
        org.invitations.filter(email=email, used_at__isnull=True, revoked_at__isnull=True).update(revoked_at=now)
        ensure_seat(org)
        token = secrets.token_urlsafe(32)
        invite = Invitation.objects.create(organization=org, email=email, token_digest=hashlib.sha256(token.encode()).hexdigest(), expires_at=now+timedelta(hours=24))
        invite.roles.set(roles)
        audit(org, request.user, "invitation.created", invite.pk, {"role_ids": [r.pk for r in roles]})
        return Response({"id": invite.pk, "token": token, "expires_at": invite.expires_at}, status=201)


@never_cache
@api_view(["POST"])
def revoke_invitation(request, org_id, invite_id):
    with transaction.atomic():
        org, _ = require_member(request, org_id, owner=True, lock=True)
        invite = org.invitations.filter(pk=invite_id, used_at__isnull=True, revoked_at__isnull=True).first()
        if not invite:
            raise NotFound()
        invite.revoked_at = timezone.now()
        invite.save(update_fields=["revoked_at"])
        audit(org, request.user, "invitation.revoked", invite.pk)
        return Response({"revoked": True})


@never_cache
@api_view(["POST"])
def accept_invitation(request):
    if not rate_allowed(request, "org-accept", str(request.user.pk), limit=10):
        return Response({"detail": "Trop de tentatives."}, status=429)
    token = object_payload(request).get("token")
    if not isinstance(token, str) or not 30 <= len(token) <= 100 or request.user.is_superuser:
        raise APIValidationError("Invitation invalide ou expirée.")
    digest = hashlib.sha256(token.encode()).hexdigest()
    with transaction.atomic():
        candidate = Invitation.objects.filter(token_digest=digest).first()
        if not candidate:
            raise APIValidationError("Invitation invalide ou expirée.")
        org = Organization.objects.select_for_update().filter(pk=candidate.organization_id, active=True).first()
        invite = Invitation.objects.select_for_update().filter(pk=candidate.pk, used_at__isnull=True, revoked_at__isnull=True, expires_at__gt=timezone.now()).first()
        if not org or not invite or not request.user.email or invite.email.lower() != request.user.email.lower():
            raise APIValidationError("Invitation invalide ou expirée.")
        if org.memberships.filter(user=request.user).exists():
            raise APIValidationError("Ce compte appartient déjà à l'organisation.")
        roles = list(invite.roles.filter(organization=org))
        if not roles:
            raise APIValidationError("Invitation invalide ou expirée.")
        ensure_seat(org, exclude_invitation=invite.pk)
        member = Membership.objects.create(organization=org, user=request.user)
        member.roles.set(roles)
        invite.used_at = timezone.now()
        invite.save(update_fields=["used_at"])
        audit(org, request.user, "invitation.accepted", invite.pk)
    # Force a fresh login; MFA becomes mandatory for all active professional members.
    from django.contrib.auth import logout
    logout(request)
    return Response({"state": "reauthenticate", "detail": "Invitation acceptée. Reconnectez-vous pour sécuriser votre accès professionnel."})


@never_cache
@api_view(["GET"])
def audit_logs(request, org_id):
    org, _ = require_member(request, org_id, owner=True)
    return Response([{"id": a.pk, "action": a.action, "target": a.target, "actor_id": a.actor_id, "created_at": a.created_at, "details": a.details} for a in org.audit_logs.all()[:100]])
