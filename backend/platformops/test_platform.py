from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from organizations.models import Organization, Membership
from organizations.services import provision_organization
from .models import Dossier, Evidence, PlatformAudit, Plan

User = get_user_model()
pytestmark = pytest.mark.django_db
BASE = "/api/v1/platform/"
PASSWORD = "Secure-demo-password-925!"

def client(user=None, verified=True):
    c = APIClient()
    if user:
        c.force_login(user)
        s = c.session
        s["mfa_verified"] = verified
        s.save()
    return c

@pytest.fixture
def setup():
    admin = User.objects.create_superuser(username="super-admin", password=PASSWORD)
    owner = User.objects.create_user(username="agency", password=PASSWORD, account_type="agency", display_name="Agence test")
    other = User.objects.create_user(username="other", password=PASSWORD, account_type="owner")
    public = User.objects.create_user(username="client", password=PASSWORD)
    org = provision_organization(owner)
    other_org = provision_organization(other)
    return admin, owner, other, public, org, other_org

def test_platform_requires_superadmin_and_mfa(setup):
    admin, owner, _, public, _, _ = setup
    for c in (client(), client(owner), client(public), client(admin,False)):
        assert c.get(BASE+"dashboard/").status_code == 403
        assert c.get(BASE+"users/").status_code == 403
    r = client(admin).get(BASE+"dashboard/")
    assert r.status_code == 200
    assert r.json()["agencies"] == 1
    assert r.json()["owners"] == 1
    assert r.json()["users"] == 4
    assert r.json()["pending"] == 0
    assert len(r.json()["signups"]) == 7
    assert sum(x["count"] for x in r.json()["signups"]) == 4

def test_org_search_and_no_private_auth_fields(setup):
    admin, _, _, _, org, _ = setup
    r = client(admin).get(BASE+"organizations/?kind=agency&q=Agence")
    assert r.status_code == 200
    assert r.json()["count"] == 1
    assert r.json()["items"][0]["id"] == str(org.pk)
    assert "password" not in r.json()["items"][0]["founder"]
    assert "mfa_seed" not in r.json()["items"][0]["founder"]

def test_org_suspension_blocks_tenant_api_and_is_audited(setup):
    admin, owner, _, _, org, _ = setup
    c = client(admin)
    owner_client = client(owner)
    url = BASE+f"organizations/{org.pk}/"
    assert c.patch(url,{"active":False},format="json").status_code == 400
    assert c.patch(url,{"active":False,"reason":"Contrôle"},format="json").status_code == 200
    assert owner_client.get(f"/api/v1/organizations/{org.pk}/").status_code == 404
    assert PlatformAudit.objects.filter(action="organization.status",target=str(org.pk)).exists()
    assert c.patch(url,{"active":True,"reason":"Contrôle terminé"},format="json").status_code == 200
    assert owner_client.get(f"/api/v1/organizations/{org.pk}/").status_code == 200

def test_user_suspension_invalidates_old_session_even_after_reactivation(setup):
    admin, _, _, public, _, _ = setup
    c = client(admin)
    old = client(public)
    assert old.get("/api/v1/auth/session/").json()["state"] == "authenticated"
    url = BASE+f"users/{public.pk}/"
    assert c.patch(url,{"active":False,"reason":"Test"},format="json").status_code == 200
    assert c.patch(url,{"active":True,"reason":"Fin du contrôle"},format="json").status_code == 200
    assert old.get("/api/v1/auth/session/").json()["state"] == "anonymous"
    assert c.patch(BASE+f"users/{admin.pk}/",{"active":False,"reason":"Test"},format="json").status_code == 403
    assert PlatformAudit.objects.filter(action="user.status").count() == 2

def test_document_workflow_and_cross_tenant_denial(setup):
    admin, owner, other, _, org, other_org = setup
    c = client(owner)
    a = client(admin)
    base = BASE+f"my/{org.pk}/"
    review = BASE+f"organizations/{org.pk}/review/"
    assert client(other).get(base+"dossier/").status_code == 404
    assert c.patch(base+"dossier/",{"address":"Bamako","reference":"REF-TEST"},format="json").status_code == 200
    assert c.post(base+"submit/",{},format="json").status_code == 400
    with patch("platformops.views.rate_allowed",return_value=True):
        assert c.post(base+"documents/",{"label":"Test","file":SimpleUploadedFile("test.pdf",b"bad",content_type="application/pdf")},format="multipart").status_code == 400
        r=c.post(base+"documents/",{"label":"Justificatif","file":SimpleUploadedFile("test.pdf",b"%PDF-1.4 test",content_type="application/pdf")},format="multipart")
    assert r.status_code == 201
    doc=r.json()["id"]
    admin_url=BASE+f"organizations/{org.pk}/documents/{doc}/"
    assert a.get(admin_url).status_code == 404
    assert client(other).get(base+f"documents/{doc}/").status_code == 404
    assert client(other).get(BASE+f"my/{other_org.pk}/documents/{doc}/").status_code == 404
    assert c.post(base+"submit/",{},format="json").json()["status"] == "submitted"
    download=a.get(admin_url)
    assert download.status_code == 200
    assert "attachment" in download["Content-Disposition"]
    assert "no-store" in download["Cache-Control"]
    assert download.content == b"%PDF-1.4 test"
    assert PlatformAudit.objects.filter(action="verification.document_downloaded").exists()
    assert c.delete(base+f"documents/{doc}/delete/").status_code == 400
    assert c.post(review,{"decision":"approved","reason":"Test"},format="json").status_code == 403
    assert a.post(review,{"decision":"rejected","reason":"Pièce à compléter"},format="json").json()["status"] == "rejected"
    assert c.get(base+"dossier/").json()["reason"] == "Pièce à compléter"
    assert c.post(base+"submit/",{},format="json").status_code == 200
    assert a.post(review,{"decision":"approved","reason":"Contrôle terminé"},format="json").json()["status"] == "approved"
    assert c.patch(base+"dossier/",{"address":"Autre"},format="json").status_code == 400

def test_manual_plan_assignment_is_not_payment(setup):
    admin, owner, _, _, org, _ = setup
    c=client(admin)
    assert client(owner).post(BASE+"plans/",{"name":"Test","monthly_xof":10000,"trial_days":14},format="json").status_code == 403
    r=c.post(BASE+"plans/",{"name":"Test","monthly_xof":10000,"trial_days":14},format="json")
    assert r.status_code == 201
    plan=r.json()["id"]
    today=timezone.localdate()
    data={"plan_id":plan,"starts_on":str(today),"ends_on":str(today+timedelta(days=30)),"reason":"Attribution test"}
    assert c.post(BASE+f"organizations/{org.pk}/subscription/",data,format="json").json()["status"] == "active"
    assert c.get(BASE+"dashboard/").json()["subscriptions"] == 1
    assert c.patch(BASE+f"plans/{plan}/",{"active":False},format="json").status_code == 200
    assert c.post(BASE+f"organizations/{org.pk}/subscription/",data,format="json").status_code == 400

def test_admin_profile_and_password_change(setup):
    admin, _, _, _, _, _ = setup
    c=client(admin)
    assert c.patch(BASE+"profile/",{"name":"Administrateur BTDIGIT"},format="json").json()["name"] == "Administrateur BTDIGIT"
    with patch("platformops.views.rate_allowed",return_value=True):
        assert c.post(BASE+"profile/password/",{"current_password":"bad","password":"New-password-937!"},format="json").status_code == 400
        assert c.post(BASE+"profile/password/",{"current_password":PASSWORD,"password":"New-password-937!"},format="json").status_code == 200
    assert c.get(BASE+"dashboard/").status_code == 403
    admin.refresh_from_db()
    assert admin.check_password("New-password-937!")
