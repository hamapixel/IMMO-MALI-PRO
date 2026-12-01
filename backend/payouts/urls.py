from django.urls import path
from . import views
urlpatterns=[
 path("<uuid:org_id>/overview/",views.overview),
 path("<uuid:org_id>/accounts/",views.accounts),
 path("<uuid:org_id>/review/",views.review),
 path("<uuid:org_id>/requests/",views.payouts),
 path("<uuid:org_id>/requests/<int:payout_id>/decision/",views.decision),
 path("<uuid:org_id>/requests/<int:payout_id>/receipt/",views.receipt),
 path("<uuid:org_id>/branches/<int:branch_id>/landlords/<int:landlord_id>/statement/",views.statement),
 path("<uuid:org_id>/branches/<int:branch_id>/landlords/<int:landlord_id>/expenses/",views.expenses),
 path("<uuid:org_id>/branches/<int:branch_id>/charge/",views.charge),
]
