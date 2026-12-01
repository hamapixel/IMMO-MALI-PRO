from django.urls import path
from . import views
urlpatterns=[
 path("<uuid:org_id>/overview/",views.overview),
 path("<uuid:org_id>/choices/<str:kind>/",views.choices),
 path("<uuid:org_id>/sales/",views.sales),
 path("<uuid:org_id>/sales/<int:sale_id>/",views.detail),
 path("<uuid:org_id>/sales/<int:sale_id>/operations/",views.operations),
 path("<uuid:org_id>/sales/<int:sale_id>/operations/<str:kind>/",views.operate),
 path("<uuid:org_id>/sales/<int:sale_id>/operations/<int:operation_id>/reverse/",views.correct),
 path("<uuid:org_id>/sales/<int:sale_id>/operations/<int:operation_id>/receipt/",views.receipt),
 path("<uuid:org_id>/sales/<int:sale_id>/decision/<str:action>/",views.decision),
 path("<uuid:org_id>/sales/<int:sale_id>/contract/",views.contract),
 path("<uuid:org_id>/report/",views.report),
]
