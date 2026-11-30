from django.urls import path
from . import views
urlpatterns=[
 path("<uuid:org_id>/summary/",views.summary),
 path("<uuid:org_id>/dues/",views.dues),
 path("<uuid:org_id>/leases/",views.lease_list),
 path("<uuid:org_id>/leases/<int:lease_id>/sync/",views.sync),
 path("<uuid:org_id>/leases/<int:lease_id>/operations/",views.operations),
 path("<uuid:org_id>/operations/<int:operation_id>/reverse/",views.reverse),
 path("<uuid:org_id>/operations/<int:operation_id>/receipt/",views.receipt),
]
