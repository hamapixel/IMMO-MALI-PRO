from django.urls import path
from . import views

urlpatterns = [
    path("csrf/", views.csrf),
    path("session/", views.session_status),
    path("register/", views.register),
    path("login/", views.sign_in),
    path("mfa/verify/", views.verify_mfa),
    path("logout/", views.sign_out),
    path("password/change/", views.change_password),
    path("password/reset/", views.reset_request),
    path("password/confirm/", views.reset_confirm),
]
