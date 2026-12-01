from django.urls import path
from . import views, push_views
urlpatterns=[
    path("push/device/",push_views.device),
    path("",views.listing),
    path("read-all/",views.mark_all),
    path("<int:pk>/read/",views.mark),
]
