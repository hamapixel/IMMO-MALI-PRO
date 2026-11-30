from django.urls import path
from . import views
urlpatterns=[
    path("<uuid:org_id>/context/",views.context),
    path("<uuid:org_id>/branches/",views.branches),
    path("<uuid:org_id>/branches/<int:branch_id>/",views.branch_update),
    path("<uuid:org_id>/branches/<int:branch_id>/assign/",views.branch_assign),
    path("<uuid:org_id>/",views.properties),
    path("<uuid:org_id>/<int:property_id>/",views.detail),
    path("<uuid:org_id>/<int:property_id>/assign/",views.property_assign),
    path("<uuid:org_id>/<int:property_id>/units/",views.units),
    path("<uuid:org_id>/<int:property_id>/units/<int:unit_id>/",views.unit_update),
    path("<uuid:org_id>/<int:property_id>/photos/",views.photo_upload),
    path("<uuid:org_id>/<int:property_id>/photos/<int:photo_id>/",views.photo),
]
