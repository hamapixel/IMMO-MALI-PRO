from django.urls import path
from . import views
urlpatterns=[
 path("public/",views.public_list),
 path("public/<uuid:reference>/",views.public_detail),
 path("public/<uuid:reference>/photos/<uuid:photo>/",views.public_photo),
 path("moderation/",views.moderation),
 path("moderation/<int:pk>/",views.moderation_detail),
 path("moderation/<int:pk>/decision/",views.moderate),
 path("moderation/<int:pk>/photos/<uuid:photo>/",views.moderation_photo),
 path("<uuid:org_id>/choices/<str:kind>/",views.choices),
 path("<uuid:org_id>/",views.listings),
 path("<uuid:org_id>/<int:pk>/",views.detail),
 path("<uuid:org_id>/<int:pk>/decision/",views.decision),
 path("<uuid:org_id>/<int:pk>/photos/",views.upload),
 path("<uuid:org_id>/<int:pk>/photos/<uuid:photo>/",views.private_photo),
]
