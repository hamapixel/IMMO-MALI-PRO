from django.urls import path
from . import views
urlpatterns=[
 path("<uuid:org_id>/choices/<str:kind>/",views.choices),
 path("<uuid:org_id>/properties/<int:property_id>/units/",views.units),
 path("<uuid:org_id>/templates/",views.templates),
 path("<uuid:org_id>/templates/<int:template_id>/",views.template_detail),
 path("<uuid:org_id>/templates/<int:template_id>/logo/",views.logo),
 path("<uuid:org_id>/",views.leases),
 path("<uuid:org_id>/<int:lease_id>/",views.detail),
 path("<uuid:org_id>/<int:lease_id>/transition/",views.transition),
 path("<uuid:org_id>/<int:lease_id>/renew/",views.renew),
 path("<uuid:org_id>/<int:lease_id>/print/",views.print_contract),
]
