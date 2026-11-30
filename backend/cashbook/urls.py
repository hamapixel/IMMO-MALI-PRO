from django.urls import path
from . import views
urlpatterns=[
 path("<uuid:org_id>/overview/",views.overview),
 path("<uuid:org_id>/journal/",views.journal),
 path("<uuid:org_id>/days/",views.days),
 path("<uuid:org_id>/manual/",views.manuals),
 path("<uuid:org_id>/branches/<int:branch_id>/open/",views.open_day),
 path("<uuid:org_id>/branches/<int:branch_id>/close/",views.close_day),
 path("<uuid:org_id>/branches/<int:branch_id>/manual/",views.create_manual),
 path("<uuid:org_id>/manual/<int:operation_id>/decision/",views.decide),
 path("<uuid:org_id>/report/",views.report),
 path("<uuid:org_id>/branches/<int:branch_id>/days/<str:day>/print/",views.day_report),
]
