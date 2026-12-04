import json
import time
from datetime import timedelta
from unittest.mock import patch

import pyotp
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.test import Client
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

from .mfa import secret_for, match_counter
from .security import IsFullyAuthenticated

User = get_user_model()
BASE = "/api/v1/auth/"
PASSWORD = "A-strong-demo-password-987"
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def allow_rate():
    with patch("accounts.views.rate_allowed", return_value=True):
        yield


def post(client, path, data):
    return client.post(BASE + path, data=json.dumps(data), content_type="application/json")


def register(client, kind="client", phone="70000001", email="demo@example.com", **extra):
    return post(client, "register/", {"name": "Démo", "phone": phone, "email": email, "account_type": kind, "password": PASSWORD, **extra})


def test_client_registration_login_logout():
    c = Client()
    assert register(c).status_code == 201
    u = User.objects.get(phone="+22370000001")
    assert u.check_password(PASSWORD)
    assert post(c, "login/", {"identity": "70 00 00 01", "password": PASSWORD}).json()["state"] == "authenticated"
    assert c.get(BASE + "session/").json()["user"]["id"] == u.pk
    assert post(c, "logout/", {}).json()["state"] == "anonymous"
    assert c.get(BASE + "session/").json()["state"] == "anonymous"


@pytest.mark.parametrize("kind", ["agency", "owner"])
def test_professional_mfa_required(kind):
    c = Client()
    assert register(c, kind=kind).status_code == 201
    response = post(c, "login/", {"identity": "DEMO@example.com", "password": PASSWORD})
    assert response.json()["state"] == "enroll"
    assert response.json()["qr"].startswith("data:image/svg+xml;base64,")
    assert "_auth_user_id" not in c.session
    assert post(c, "mfa/verify/", {"code": "wrong"}).status_code == 401
    code = pyotp.TOTP(response.json()["secret"]).now()
    result = post(c, "mfa/verify/", {"code": code}).json()
    assert result["state"] == "authenticated"
    assert len(result["recovery_codes"]) == 8
    u = User.objects.get(email="demo@example.com")
    assert u.mfa_enabled
    assert result["recovery_codes"][0] not in u.recovery_hashes
    assert c.session["mfa_verified"] is True
    assert 6*86400 < c.session.get_expiry_age() <= 7*86400
    post(c, "logout/", {})
    assert post(c, "login/", {"identity": u.phone, "password": PASSWORD}).json()["state"] == "mfa"
    assert post(c, "mfa/verify/", {"code": code}).status_code == 401
    recovery = result["recovery_codes"][0]
    assert post(c, "mfa/verify/", {"code": recovery, "recovery": True}).status_code == 200
    post(c, "logout/", {})
    post(c, "login/", {"identity": u.phone, "password": PASSWORD})
    assert post(c, "mfa/verify/", {"code": recovery, "recovery": True}).status_code == 401


def test_superuser_cannot_bypass_mfa():
    c = Client()
    User.objects.create_superuser(username="admin-demo", email="admin@example.com", password=PASSWORD)
    response = post(c, "login/", {"identity": "admin-demo", "password": PASSWORD})
    assert response.json()["state"] == "enroll"
    assert "_auth_user_id" not in c.session
    code = pyotp.TOTP(response.json()["secret"]).now()
    result = post(c, "mfa/verify/", {"code": code})
    assert result.status_code == 200
    assert result.json()["user"]["name"] == "admin-demo"
    assert result.json()["user"]["account_type"] == "superadmin"
    assert c.get(BASE + "session/").json()["user"]["name"] == "admin-demo"
    assert 11*3600 < c.session.get_expiry_age() <= 12*3600


def test_public_registration_cannot_set_privileges():
    c = Client()
    assert register(c, is_superuser=True, is_staff=True, mfa_enabled=True).status_code == 201
    u = User.objects.get(phone="+22370000001")
    assert not u.is_superuser and not u.is_staff and not u.mfa_enabled
    assert register(c, kind="superadmin", phone="70000002", email="x@example.com").status_code == 400


def test_duplicate_normalized_phone_and_email():
    c = Client()
    assert register(c).status_code == 201
    assert register(c, phone="+22370000001", email="other@example.com").status_code == 409
    assert register(c, phone="70000002", email="DEMO@EXAMPLE.COM").status_code == 409


def test_csrf_enforced():
    c = Client(enforce_csrf_checks=True)
    assert post(c, "register/", {}).status_code == 403
    token = c.get(BASE + "csrf/").json()["csrfToken"]
    response = c.post(BASE + "register/", data=json.dumps({"name":"Démo","phone":"70000003","account_type":"client","password":PASSWORD}), content_type="application/json", HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 201


def test_pending_expiry():
    c = Client()
    register(c, kind="owner")
    post(c, "login/", {"identity":"70000001","password":PASSWORD})
    s = c.session
    pending = s["pending_auth"]
    pending["expires"] = time.time()-1
    s["pending_auth"] = pending
    s.save()
    assert post(c, "mfa/verify/", {"code":"123456"}).status_code == 401


def test_password_reset_invalidates_sessions_and_token():
    c = Client()
    register(c)
    post(c, "login/", {"identity":"70000001","password":PASSWORD})
    u=User.objects.get(phone="+22370000001")
    token=default_token_generator.make_token(u)
    uid=urlsafe_base64_encode(force_bytes(u.pk))
    other=Client()
    data={"uid":uid,"token":token,"password":"New-strong-password-847"}
    assert post(other,"password/confirm/",data).status_code == 200
    assert c.get(BASE+"session/").json()["state"]=="anonymous"
    assert post(other,"password/confirm/",data).status_code==400


def test_reset_response_generic():
    c=Client()
    register(c)
    with patch("accounts.views.send_reset_link.delay") as delay:
        a=post(c,"password/reset/",{"email":"demo@example.com"})
        b=post(c,"password/reset/",{"email":"unknown@example.com"})
    assert a.json()==b.json()
    assert delay.call_count==2


def test_rate_limit_denies_login():
    with patch("accounts.views.rate_allowed", return_value=False):
        assert post(Client(),"login/",{"identity":"70000001","password":PASSWORD}).status_code==429


def test_wrong_password():
    c=Client()
    register(c)
    assert post(c,"login/",{"identity":"70000001","password":"wrong"}).status_code==401
    assert "_auth_user_id" not in c.session


def test_workspace_session_survives_two_days_but_has_fixed_expiry():
    c=Client()
    assert register(c).status_code==201
    assert post(c,"login/",{"identity":"70000001","password":PASSWORD}).json()["state"]=="authenticated"
    now=timezone.now()
    expiry=c.session.get_expiry_date()
    assert timedelta(days=6)<expiry-now<=timedelta(days=7)
    with patch("django.utils.timezone.now",return_value=now+timedelta(days=2)):
        assert c.get(BASE+"session/").json()["state"]=="authenticated"
        assert c.session.get_expiry_date()==expiry
    with patch("django.utils.timezone.now",return_value=now+timedelta(days=8)):
        assert c.get(BASE+"session/").json()["state"]=="anonymous"


def test_workspace_cookies_are_isolated_from_other_localhost_apps(settings):
    c=Client(enforce_csrf_checks=True)
    assert settings.SESSION_COOKIE_NAME=="immo_mali_sessionid"
    assert settings.CSRF_COOKIE_NAME=="immo_mali_csrftoken"
    csrf=c.get(BASE+"csrf/").json()["csrfToken"]
    assert c.post(BASE+"register/",data=json.dumps({"name":"Démo","phone":"70000001","account_type":"client","password":PASSWORD}),content_type="application/json",HTTP_X_CSRFTOKEN=csrf).status_code==201
    response=c.post(BASE+"login/",data=json.dumps({"identity":"70000001","password":PASSWORD}),content_type="application/json",HTTP_X_CSRFTOKEN=csrf)
    assert response.json()["state"]=="authenticated"
    immo_cookie=c.cookies[settings.SESSION_COOKIE_NAME].value
    # Browser cookies are shared across ports; a different Django project can
    # write its default cookies without altering our application's cookies.
    c.cookies["sessionid"]="foreign-session-not-owned-by-immo"
    c.cookies["csrftoken"]="x"*32
    for _ in range(3):
        assert c.get(BASE+"session/").json()["state"]=="authenticated"
        assert c.cookies[settings.SESSION_COOKIE_NAME].value==immo_cookie
    csrf=c.get(BASE+"csrf/").json()["csrfToken"]
    assert c.post(BASE+"logout/",data="{}",content_type="application/json",HTTP_X_CSRFTOKEN=csrf).json()["state"]=="anonymous"
    assert c.cookies["sessionid"].value=="foreign-session-not-owned-by-immo"
    assert c.cookies["csrftoken"].value=="x"*32
    assert c.get(BASE+"session/").json()["state"]=="anonymous"


def test_change_password_preserves_current_session_and_invalidates_other_sessions():
    c, other = Client(), Client()
    assert register(c).status_code == 201
    for browser in (c, other):
        assert post(browser, "login/", {"identity": "70000001", "password": PASSWORD}).status_code == 200
    new = "Another-strong-password-824!"
    payload = {"current_password": PASSWORD, "new_password": new, "confirmation": new}
    assert post(c, "password/change/", {**payload, "current_password": "wrong"}).status_code == 400
    assert post(c, "password/change/", {**payload, "confirmation": "different"}).status_code == 400
    assert post(c, "password/change/", payload).status_code == 200
    assert c.get(BASE + "session/").json()["state"] == "authenticated"
    assert other.get(BASE + "session/").json()["state"] == "anonymous"
    assert User.objects.get(phone="+22370000001").check_password(new)
    assert post(Client(), "password/change/", payload).status_code == 403
