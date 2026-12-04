from django.urls import path
from . import views

urlpatterns = [
    path('subscriptions/<uuid:org_id>/live/history/',views.live_history),
    path('subscriptions/<uuid:org_id>/live/start/',views.live_start),
    path('live/<uuid:payment_id>/refresh/',views.live_refresh),
    path('subscriptions/<uuid:org_id>/history/',views.history),
    path('intents/<uuid:intent_id>/sandbox/start/',views.start_checkout),
    path('intents/<uuid:intent_id>/sandbox/refresh/',views.refresh_checkout),
    path("subscriptions/<uuid:org_id>/prepare/",views.subscription),
    path("intents/<uuid:intent_id>/",views.detail),
]
