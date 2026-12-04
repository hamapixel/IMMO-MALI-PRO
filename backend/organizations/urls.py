from django.urls import path
from . import views, branding

urlpatterns = [
    path("", views.organizations),
    path("invitations/accept/", views.accept_invitation),
    path("<uuid:org_id>/", views.detail),
    path("<uuid:org_id>/branding/", branding.branding),
    path("<uuid:org_id>/branding/<str:kind>/", branding.brand_image),
    path("<uuid:org_id>/roles/", views.roles),
    path("<uuid:org_id>/roles/<int:role_id>/", views.update_role),
    path("<uuid:org_id>/members/", views.members),
    path("<uuid:org_id>/members/<int:member_id>/", views.update_member),
    path("<uuid:org_id>/invitations/", views.invitations),
    path("<uuid:org_id>/invitations/<int:invite_id>/revoke/", views.revoke_invitation),
    path("<uuid:org_id>/audit/", views.audit_logs),
]
