from django.urls import path
from . import views
urlpatterns=[
 path("<uuid:org_id>/overview/",views.overview),
 path("<uuid:org_id>/developments/",views.developments),
 path("<uuid:org_id>/developments/<int:development_id>/series/",views.series),
 path("<uuid:org_id>/series/",views.series_choices),
 path("<uuid:org_id>/parcels/",views.parcels),
 path("<uuid:org_id>/parcels/<int:parcel_id>/",views.detail),
 path("<uuid:org_id>/parcels/<int:parcel_id>/status/",views.change_status),
 path("<uuid:org_id>/parcels/<int:parcel_id>/reserve/",views.reserve),
 path("<uuid:org_id>/parcels/<int:parcel_id>/documents/",views.documents),
 path("<uuid:org_id>/parcels/<int:parcel_id>/documents/<int:document_id>/",views.document),
 path("<uuid:org_id>/reservations/",views.reservations),
 path("<uuid:org_id>/reservations/<int:reservation_id>/release/",views.release),
 path("<uuid:org_id>/reservations/<int:reservation_id>/receipt/",views.receipt),
 path("<uuid:org_id>/report/",views.report),
]
