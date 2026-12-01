from django.urls import path
from . import views

urlpatterns = [
    path('sandbox/ipn/',views.ipn),
    path('intents/<uuid:intent_id>/sandbox/start/',views.start_checkout),
    path('intents/<uuid:intent_id>/sandbox/refresh/',views.refresh_checkout),
    path("subscriptions/<uuid:org_id>/prepare/",views.subscription),
    path("rent/<int:grant_id>/prepare/",views.rent),
    path("intents/<uuid:intent_id>/",views.detail),
]
