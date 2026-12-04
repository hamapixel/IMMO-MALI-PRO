from django.urls import path
from . import views
urlpatterns=[
 path("manage/<uuid:org_id>/<int:client_id>/",views.manage),
 path("claim/",views.claim),
 path("requests/",views.direct_requests),
 path("requests/<uuid:org_id>/",views.review_requests),
 path("requests/<uuid:org_id>/<int:request_id>/",views.review_requests),
 path("links/",views.links),
 path("<int:grant_id>/maintenance/",views.maintenance),
 path("<int:grant_id>/<str:role>/overview/",views.overview),
 path("<int:grant_id>/<str:role>/installments/<int:sale_id>/",views.installments),
 path("<int:grant_id>/<str:role>/documents/<str:kind>/<int:pk>/",views.documents),
 path("<int:grant_id>/<str:role>/<str:section>/",views.records),
]
