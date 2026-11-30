from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import BasePermission
from .models import Membership
from .services import has_permission
from accounts.security import IsFullyAuthenticated


class OrganizationPermission(BasePermission):
    """Use alongside IsFullyAuthenticated; views must scope object queries too."""
    def has_permission(self, request, view):
        if not IsFullyAuthenticated().has_permission(request, view):
            return False
        org_id = view.kwargs.get("org_id")
        member = Membership.objects.select_related("organization", "user").filter(
            organization_id=org_id, organization__active=True, user=request.user, active=True
        ).first()
        if not member:
            raise NotFound()
        required = getattr(view, "required_permission", None)
        if not required or not has_permission(member, required):
            raise PermissionDenied()
        request.organization_membership = member
        request.organization = member.organization
        return True

    def has_object_permission(self, request, view, obj):
        return getattr(obj, "organization_id", None) == request.organization.pk
