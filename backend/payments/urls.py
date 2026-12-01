from django.urls import path
from . import views

urlpatterns = [
    path("subscriptions/<uuid:org_id>/prepare/",views.subscription),
    path("rent/<int:grant_id>/prepare/",views.rent),
    path("intents/<uuid:intent_id>/",views.detail),
]
