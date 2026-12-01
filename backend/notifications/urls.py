from django.urls import path
from . import views
urlpatterns=[
    path("",views.listing),
    path("read-all/",views.mark_all),
    path("<int:pk>/read/",views.mark),
]
