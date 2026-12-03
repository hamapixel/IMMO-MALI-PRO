from django.urls import path, include
from core.views import live, ready
from core.reports import report
from core.dashboard import dashboard

urlpatterns = [
    path('api/v1/dashboard/<uuid:org_id>/', dashboard),
    path('api/v1/notifications/', include('notifications.urls')),
    path('api/v1/payments/', include('payments.urls')),
    path('api/v1/reports/<uuid:org_id>/<str:kind>/', report),
    path('api/v1/marketplace/', include('marketplace.urls')),
    path('api/v1/client-portal/', include('clientportal.urls')),
    path('api/v1/operations/', include('operations.urls')),
    path('api/v1/sales/', include('sales.urls')),
    path('api/v1/land/', include('land.urls')),
    path('api/v1/payouts/', include('payouts.urls')),
    path('api/v1/cash/', include('cashbook.urls')),
    path('api/v1/rentals/', include('rentals.urls')),
    path('api/v1/leases/', include('leases.urls')),
    path('api/v1/clients/', include('clients.urls')),
    path('api/v1/properties/', include('properties.urls')),
    path('api/v1/platform/', include('platformops.urls')),
    path('api/v1/organizations/', include('organizations.urls')),
    path('api/v1/auth/', include('accounts.urls')),
    path("api/v1/health/live/", live, name="health-live"),
    path("api/v1/health/ready/", ready, name="health-ready"),
]
