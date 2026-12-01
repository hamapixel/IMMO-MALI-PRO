from django.urls import path
from . import views
urlpatterns=[
 path("<uuid:org_id>/providers/",views.providers),
 path("<uuid:org_id>/providers/<int:pk>/",views.provider_detail),
 path("<uuid:org_id>/prospect/<int:pk>/convert/",views.convert),
 path("<uuid:org_id>/maintenance/<int:pk>/expenses/",views.expenses),
 path("<uuid:org_id>/maintenance/<int:pk>/evidence/",views.evidence),
 path("<uuid:org_id>/maintenance/<int:pk>/evidence/<int:evidence_id>/",views.evidence_file),
 path("<uuid:org_id>/<str:kind>/context/",views.context),
 path("<uuid:org_id>/<str:kind>/overview/",views.overview),
 path("<uuid:org_id>/<str:kind>/performance/",views.performance),
 path("<uuid:org_id>/<str:kind>/choices/<str:choice>/",views.choices),
 path("<uuid:org_id>/<str:kind>/report/",views.report),
 path("<uuid:org_id>/<str:kind>/<int:pk>/transition/",views.transition),
 path("<uuid:org_id>/<str:kind>/<int:pk>/",views.detail),
 path("<uuid:org_id>/<str:kind>/",views.items),
]
