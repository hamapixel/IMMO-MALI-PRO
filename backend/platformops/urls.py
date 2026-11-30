from django.urls import path
from . import views

urlpatterns = [
    path("dashboard/",views.dashboard),
    path("organizations/",views.organizations),
    path("organizations/<uuid:org_id>/",views.organization),
    path("organizations/<uuid:org_id>/review/",views.review_dossier),
    path("organizations/<uuid:org_id>/documents/<int:doc_id>/",views.admin_document),
    path("organizations/<uuid:org_id>/subscription/",views.assign_subscription),
    path("users/",views.users),
    path("users/<int:user_id>/",views.user_status),
    path("plans/",views.plans),
    path("public/plans/",views.public_plans),
    path("plans/catalog/",views.plan_catalog),
    path("plans/<int:plan_id>/",views.plan_status),
    path("audit/",views.audit_list),
    path("profile/",views.profile),
    path("profile/password/",views.change_password),
    path("my/<uuid:org_id>/dossier/",views.own_dossier),
    path("my/<uuid:org_id>/plan/",views.own_plan),
    path("my/<uuid:org_id>/documents/",views.upload_document),
    path("my/<uuid:org_id>/documents/<int:doc_id>/",views.own_document),
    path("my/<uuid:org_id>/documents/<int:doc_id>/delete/",views.delete_document),
    path("my/<uuid:org_id>/submit/",views.submit_dossier),
]
