import hashlib
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.exceptions import NotFound, PermissionDenied

from .models import AuditLog, Invitation, Membership, Organization, Role
from .permissions import OrganizationPermission
from .services import provision_organization, permission_codes

User = get_user_model()
BASE = "/api/v1/organizations/"
PASSWORD = "A-secure-test-password-983"
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def allow_rate():
    with patch("organizations.views.rate_allowed", return_value=True):
        yield


def account(name, kind="client"):
    return User.objects.create_user(username=name, email=name+"@example.com", display_name=name, account_type=kind, password=PASSWORD)


def logged(user, verified=True):
    client = APIClient()
    client.force_login(user)
    session = client.session
    session["mfa_verified"] = verified
    session.save()
    return client


def url(org, suffix=""):
    return BASE + str(org.pk) + "/" + suffix


@pytest.fixture
def tenants():
    a = account("agency-a", "agency")
    b = account("owner-b", "owner")
    return a, b, provision_organization(a), provision_organization(b)


def test_registration_provisions_professional_organization():
    c = APIClient()
    with patch("accounts.views.rate_allowed", return_value=True):
        response = c.post("/api/v1/auth/register/", {"name":"Nouvelle agence","phone":"70000123","email":"new@example.com","account_type":"agency","password":PASSWORD}, format="json")
    assert response.status_code == 201
    user = User.objects.get(email="new@example.com")
    org = Organization.objects.get(founder=user)
    assert org.name == "Nouvelle agence"
    assert org.memberships.get(user=user).active
    assert org.roles.count() == 4
    assert provision_organization(user).pk == org.pk
    assert org.roles.count() == 4


def test_client_has_no_organization_and_cannot_create_one():
    u = account("ordinary")
    assert provision_organization(u) is None
    c = logged(u, False)
    assert c.get(BASE).json() == []
    assert c.post(BASE, {"name":"Fake"}, format="json").status_code == 405


def test_founder_works_alone_with_all_permissions(tenants):
    a, _, org, _ = tenants
    c = logged(a)
    r = c.get(BASE).json()
    assert len(r) == 1
    assert r[0]["id"] == str(org.pk)
    assert r[0]["is_owner"]
    assert {"employee.manage", "role.manage", "land.sell", "rent.collect"} <= set(r[0]["permissions"])
    assert len(c.get(url(org,"members/")).json()) == 1


def test_no_access_without_mfa(tenants):
    a, _, org, _ = tenants
    c = logged(a, False)
    assert c.get(BASE).status_code == 403
    assert c.get(url(org)).status_code == 403


@pytest.mark.parametrize("suffix", ["", "roles/", "members/", "invitations/", "audit/"])
def test_cross_tenant_reads_return_404(tenants, suffix):
    a, _, _, other = tenants
    assert logged(a).get(url(other,suffix)).status_code == 404


def test_cross_tenant_role_mutation_and_assignment_denied(tenants):
    a, b, org, other = tenants
    foreign_role = other.roles.first()
    c = logged(a)
    assert c.patch(url(org,f"roles/{foreign_role.pk}/"), {"name":"Modified","permissions":[]}, format="json").status_code == 404
    assert c.patch(url(other,f"roles/{foreign_role.pk}/"), {"name":"Modified","permissions":[]}, format="json").status_code == 404
    assert c.post(url(org,"invitations/"), {"email":"invite@example.com","role_ids":[foreign_role.pk]}, format="json").status_code == 400
    employee = account("staff-a")
    member = Membership.objects.create(organization=org,user=employee)
    assert c.patch(url(org,f"members/{member.pk}/"), {"role_ids":[foreign_role.pk]}, format="json").status_code == 400
    assert not member.roles.exists()


def test_founder_creates_and_edits_custom_role(tenants):
    a, _, org, _ = tenants
    c = logged(a)
    r = c.post(url(org,"roles/"), {"name":"Polyvalent terrain","permissions":["property.view","rent.collect"]}, format="json")
    assert r.status_code == 201
    role_id = r.json()["id"]
    assert c.patch(url(org,f"roles/{role_id}/"), {"name":"Polyvalent terrain","permissions":["listing.publish"]}, format="json").status_code == 200
    assert AuditLog.objects.filter(organization=org,action="role.updated").exists()
    assert c.post(url(org,"roles/"), {"name":"Admin bis","permissions":["role.manage"]}, format="json").status_code == 400


def test_multiple_roles_and_revocation_are_effective_without_relogin(tenants):
    a, _, org, _ = tenants
    employee = account("multi-role")
    member = Membership.objects.create(organization=org, user=employee)
    roles = [org.roles.get(name="Agent immobilier"), org.roles.get(name="Agent de recouvrement")]
    member.roles.set(roles)
    c = logged(employee)
    perms = c.get(url(org)).json()["permissions"]
    assert {"property.view","rent.collect"} <= set(perms)
    assert "role.manage" not in perms
    assert c.get(url(org,"roles/")).status_code == 403
    assert c.post(url(org,"roles/"), {"name":"Admin","permissions":[]}, format="json").status_code == 403
    owner = logged(a)
    assert owner.patch(url(org,f"roles/{roles[0].pk}/"), {"name":roles[0].name,"permissions":[]}, format="json").status_code == 200
    assert "property.view" not in c.get(url(org)).json()["permissions"]
    assert owner.patch(url(org,f"members/{member.pk}/"), {"active":False}, format="json").status_code == 200
    assert c.get(url(org)).status_code == 404
    assert c.get(BASE).json() == []
    assert owner.patch(url(org,f"members/{member.pk}/"), {"active":True}, format="json").status_code == 200
    assert c.get(url(org)).status_code == 200


def test_founder_cannot_suspend_self(tenants):
    a, _, org, _ = tenants
    member = org.memberships.get(user=a)
    assert logged(a).patch(url(org,f"members/{member.pk}/"), {"active":False}, format="json").status_code == 403


def test_invitation_is_private_single_use_and_requires_mfa_after_acceptance(tenants):
    a, _, org, _ = tenants
    target = account("invite-target")
    wrong = account("wrong-target")
    owner = logged(a)
    role = org.roles.get(name="Comptable")
    r = owner.post(url(org,"invitations/"), {"email":target.email,"role_ids":[role.pk]}, format="json")
    assert r.status_code == 201
    token = r.json()["token"]
    stored = Invitation.objects.get(pk=r.json()["id"])
    assert stored.token_digest == hashlib.sha256(token.encode()).hexdigest()
    assert token not in str(owner.get(url(org,"invitations/")).json())
    assert logged(wrong,False).post(BASE+"invitations/accept/", {"token":token}, format="json").status_code == 400
    old_session = logged(target,False)
    client = logged(target,False)
    assert client.post(BASE+"invitations/accept/", {"token":token}, format="json").status_code == 200
    assert "_auth_user_id" not in client.session
    assert old_session.get(BASE).status_code == 403
    target.refresh_from_db()
    assert target.requires_mfa
    verified = logged(target)
    assert verified.get(url(org)).status_code == 200
    assert "cash.manage" in verified.get(url(org)).json()["permissions"]
    assert verified.post(BASE+"invitations/accept/", {"token":token}, format="json").status_code == 400


def test_revoked_and_expired_invitations_cannot_be_accepted(tenants):
    a, _, org, _ = tenants
    target = account("expired-target")
    owner = logged(a)
    role = org.roles.first()
    data = {"email":target.email,"role_ids":[role.pk]}
    first = owner.post(url(org,"invitations/"),data,format="json").json()
    assert owner.post(url(org,f"invitations/{first['id']}/revoke/"),{},format="json").status_code == 200
    client = logged(target,False)
    assert client.post(BASE+"invitations/accept/",{"token":first["token"]},format="json").status_code == 400
    second = owner.post(url(org,"invitations/"),data,format="json").json()
    Invitation.objects.filter(pk=second["id"]).update(expires_at=timezone.now()-timedelta(seconds=1))
    assert client.post(BASE+"invitations/accept/",{"token":second["token"]},format="json").status_code == 400


def test_defensive_permission_scope_ignores_foreign_role(tenants):
    a, _, org, other = tenants
    employee = account("invalid-role")
    member = Membership.objects.create(organization=org,user=employee)
    member.roles.add(other.roles.get(name="Comptable"))
    assert permission_codes(member) == set()


def test_reusable_permission_checks_org_and_capability(tenants):
    a, _, org, other = tenants
    employee = account("scoped")
    member = Membership.objects.create(organization=org,user=employee)
    member.roles.add(org.roles.get(name="Agent immobilier"))
    request = SimpleNamespace(user=employee, session={"mfa_verified":True})
    view = SimpleNamespace(kwargs={"org_id":org.pk},required_permission="property.view")
    permission = OrganizationPermission()
    assert permission.has_permission(request,view)
    assert permission.has_object_permission(request,view,SimpleNamespace(organization_id=org.pk))
    assert not permission.has_object_permission(request,view,SimpleNamespace(organization_id=other.pk))
    view.required_permission="land.sell"
    with pytest.raises(PermissionDenied):
        permission.has_permission(request,view)
    view.kwargs={"org_id":other.pk}
    with pytest.raises(NotFound):
        permission.has_permission(request,view)


def test_superadmin_has_no_implicit_tenant_access(tenants):
    _, _, org, _ = tenants
    admin = User.objects.create_superuser(username="platform-admin",email="admin@example.com",password=PASSWORD)
    c = logged(admin)
    assert c.get(BASE).json() == []
    assert c.get(url(org)).status_code == 404


def test_session_csrf_required_for_mutations(tenants):
    a, _, org, _ = tenants
    c = APIClient(enforce_csrf_checks=True)
    c.force_login(a)
    s = c.session
    s["mfa_verified"] = True
    s.save()
    assert c.post(url(org,"roles/"),{"name":"No CSRF","permissions":[]},format="json").status_code == 403


def test_malformed_payload_rejected(tenants):
    a, _, org, _ = tenants
    c = logged(a)
    assert c.post(url(org,"roles/"), [], format="json").status_code == 400
    assert c.post(url(org,"invitations/"), [], format="json").status_code == 400


def test_invitation_response_is_not_cacheable(tenants):
    a, _, org, _ = tenants
    response = logged(a).post(url(org,"invitations/"), {"email":"private@example.com","role_ids":[org.roles.first().pk]}, format="json")
    assert response.status_code == 201
    assert "no-store" in response["Cache-Control"]


def test_private_organization_branding(tenants, monkeypatch):
    import io
    from PIL import Image
    from django.core.files.uploadedfile import SimpleUploadedFile
    a, b, org, outside = tenants
    monkeypatch.setattr("organizations.branding.rate_allowed", lambda *args, **kwargs: True)
    raw = io.BytesIO()
    Image.new("RGB", (100, 50), "#17634d").save(raw, "PNG")
    c = logged(a)
    target = url(org, "branding/")
    assert c.get(target).json()["banner"] is False
    result = c.post(target, {"slogan": "Votre immobilier", "banner": SimpleUploadedFile("banner.png", raw.getvalue(), content_type="image/png")}, format="multipart")
    assert result.status_code == 200, result.content
    assert result.json()["banner"] and result.json()["slogan"] == "Votre immobilier"
    photo = c.get(url(org, "branding/banner/"))
    assert photo.status_code == 200 and photo["Content-Type"] == "image/jpeg"
    assert logged(b).get(target).status_code == 404
    assert logged(b).get(url(org, "branding/banner/")).status_code == 404
    assert logged(a, False).get(target).status_code == 403
    assert c.post(target, {"slogan": "X", "logo": SimpleUploadedFile("bad.png", b"not an image", content_type="image/png")}, format="multipart").status_code == 400
    assert c.post(target, {"slogan": "Votre immobilier", "remove_banner": "true"}, format="multipart").json()["banner"] is False


def test_branding_accepts_logo_and_banner_in_one_request(tenants, monkeypatch):
    import io
    from PIL import Image
    from django.core.files.uploadedfile import SimpleUploadedFile
    a, _, org, _ = tenants
    monkeypatch.setattr("organizations.branding.rate_allowed", lambda *args, **kwargs: True)
    raw = io.BytesIO()
    Image.new("RGB", (120, 60), "#17634d").save(raw, "PNG")

    def image(name):
        return SimpleUploadedFile(name, raw.getvalue(), content_type="image/png")

    # Match the real browser authentication path, including multipart parsing during CSRF.
    from django.conf import settings
    assert settings.DATA_UPLOAD_MAX_NUMBER_FILES == 2
    c = APIClient(enforce_csrf_checks=True)
    c.force_login(a)
    s = c.session
    s["mfa_verified"] = True
    s.save()
    target = url(org, "branding/")
    token = c.get("/api/v1/auth/csrf/").json()["csrfToken"]
    c.credentials(HTTP_X_CSRFTOKEN=token)
    result = c.post(target, {"slogan": "Votre immobilier", "logo": image("logo.png"), "banner": image("banner.png")}, format="multipart")
    assert result.status_code == 200, result.content
    assert result.json()["logo"] and result.json()["banner"]
    for kind in ("logo", "banner"):
        photo = c.get(url(org, f"branding/{kind}/"))
        assert photo.status_code == 200 and photo["Content-Type"] == "image/jpeg"
    duplicate = c.post(target, {"slogan": "Ne pas enregistrer", "logo": [image("a.png"), image("b.png")]}, format="multipart")
    assert duplicate.status_code == 400
    invalid = c.post(target, {"slogan": "Ne pas enregistrer", "logo": image("new.png"), "banner": SimpleUploadedFile("bad.png", b"invalid", content_type="image/png")}, format="multipart")
    assert invalid.status_code == 400
    assert c.get(target).json() == result.json()
