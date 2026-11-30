from django.urls import path
from . import views
urlpatterns=[
    path("<uuid:org_id>/ownerships/",views.ownerships),
    path("<uuid:org_id>/mandates/",views.mandates),
    path("<uuid:org_id>/mandates/<int:mandate_id>/",views.mandate_detail),
    path("<uuid:org_id>/mandates/<int:mandate_id>/transition/",views.transition),
    path("<uuid:org_id>/<str:role>/",views.clients),
    path("<uuid:org_id>/<str:role>/<int:client_id>/",views.detail),
    path("<uuid:org_id>/<str:role>/<int:client_id>/role/",views.add_role),
    path("<uuid:org_id>/<str:role>/<int:client_id>/assign/",views.assignments),
    path("<uuid:org_id>/<str:role>/<int:client_id>/documents/",views.documents),
    path("<uuid:org_id>/<str:role>/<int:client_id>/documents/<int:document_id>/",views.document),
]
