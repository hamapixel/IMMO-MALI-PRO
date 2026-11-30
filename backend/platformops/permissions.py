from accounts.security import IsFullyAuthenticated

class PlatformAdmin(IsFullyAuthenticated):
    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.is_superuser and request.session.get("mfa_verified") is True
