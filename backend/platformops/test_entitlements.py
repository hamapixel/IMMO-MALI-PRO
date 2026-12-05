from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from organizations.models import Membership
from organizations.services import provision_organization, permission_codes
from .models import Plan, Subscription
from .entitlements import used_seats

pytestmark = pytest.mark.django_db
User = get_user_model()
BASE = "/api/v1/platform/"
PASSWORD = "Secure-demo-password-927!"

def client(u):
    c = APIClient()
    c.force_login(u)
    s = c.session
    s["mfa_verified"] = True
    s.save()
    return c

@pytest.fixture
def setup():
    admin = User.objects.create_superuser(username="platform", password=PASSWORD)
    founder = User.objects.create_user(username="founder", account_type="agency", password=PASSWORD)
    org = provision_organization(founder)
    return client(admin), founder, org

def assign(c,org,plan):
    today = timezone.localdate()
    return c.post(BASE+f"organizations/{org.pk}/subscription/", {"plan_id":plan.pk,"starts_on":str(today),"ends_on":str(today+timedelta(days=30)),"reason":"Test"},format="json")

def test_configurable_modules_and_limits(setup):
    c, founder, org = setup
    data = {"name":"Essentiel","monthly_xof":10000,"trial_days":14,"modules":["property","rental"],"max_agents":2,"max_agencies":1,"max_properties":50,"max_listings":None}
    assert c.post(BASE+"plans/",{**data,"max_agents":-1},format="json").status_code == 400
    assert c.post(BASE+"plans/",{**data,"modules":["fake"]},format="json").status_code == 400
    r = c.post(BASE+"plans/",data,format="json")
    assert r.status_code == 201
    p = Plan.objects.get(pk=r.json()["id"])
    assert p.max_agents == 2
    assert p.max_listings is None
    assert c.patch(BASE+f"plans/{p.pk}/",{**data,"max_agents":3},format="json").status_code == 200
    p.refresh_from_db()
    assert p.max_agents == 3
    assert assign(c,org,p).status_code == 200
    assert c.patch(BASE+f"plans/{p.pk}/",{**data,"max_agents":5},format="json").status_code == 400
    perms = permission_codes(org.memberships.get(user=founder))
    assert {"property.view","rent.collect","role.manage"} <= perms
    assert "land.sell" not in perms
    assert "listing.publish" not in perms
    staff = User.objects.create_user(username="staff",password=PASSWORD)
    m = Membership.objects.create(user=staff,organization=org)
    m.roles.add(org.roles.get(name="Agent immobilier"))
    assert "property.view" in permission_codes(m)
    assert "listing.publish" not in permission_codes(m)
    other = User.objects.create_user(username="other",account_type="agency",password=PASSWORD)
    other_org = provision_organization(other)
    assert "land.sell" in permission_codes(other_org.memberships.get(user=other))
    assert client(other).get(BASE+f"my/{org.pk}/plan/").status_code == 404
    assert client(founder).get(BASE+f"my/{org.pk}/plan/").json()["used_agents"] == 1

def test_invitation_reserves_seat_and_revocation_releases_it(setup):
    c, founder, org = setup
    p = Plan.objects.create(name="Solo plus",monthly_xof=5000,max_agents=1)
    assert assign(c,org,p).status_code == 200
    director = client(founder)
    base = f"/api/v1/organizations/{org.pk}/"
    role = org.roles.first()
    def invite(email):
        return director.post(base+"invitations/",{"email":email,"role_ids":[role.pk]},format="json")
    with patch("organizations.views.rate_allowed",return_value=True):
        first = invite("employee@example.com")
        assert first.status_code == 201
        assert used_seats(org) == 1
        assert invite("second@example.com").status_code == 400
        replacement = invite("employee@example.com")
        assert replacement.status_code == 201
        assert used_seats(org) == 1
        staff = User.objects.create_user(username="employee",email="employee@example.com",password=PASSWORD)
        assert client(staff).post("/api/v1/organizations/invitations/accept/",{"token":replacement.json()["token"]},format="json").status_code == 200
        assert used_seats(org) == 1
        assert invite("second@example.com").status_code == 400
        member=org.memberships.get(user=staff)
        assert director.patch(base+f"members/{member.pk}/",{"active":False},format="json").status_code == 200
        next_invite=invite("second@example.com")
        assert next_invite.status_code == 201
        assert director.patch(base+f"members/{member.pk}/",{"active":True},format="json").status_code == 400
        assert director.post(base+f"invitations/{next_invite.json()['id']}/revoke/",{},format="json").status_code == 200
        assert director.patch(base+f"members/{member.pk}/",{"active":True},format="json").status_code == 200
    solo=Plan.objects.create(name="Solo",monthly_xof=0,max_agents=0)
    assert assign(c,org,solo).status_code == 400
    assert Subscription.objects.get(organization=org).plan_id == p.pk

def test_expiry_does_not_expand_capabilities(setup):
    c, founder, org = setup
    p=Plan.objects.create(name="Sans foncier",monthly_xof=1000,modules=["property"],max_agents=0)
    assert assign(c,org,p).status_code == 200
    Subscription.objects.filter(organization=org).update(starts_on=timezone.localdate()-timedelta(days=2),ends_on=timezone.localdate()-timedelta(days=1))
    assert "land.sell" not in permission_codes(org.memberships.get(user=founder))


def test_public_catalog_requires_explicit_publication_and_active_status(setup):
    c, founder, org = setup
    data = {"name":"Pro annuel","monthly_xof":12000,"annual_xof":110000,"pricing_kind":"paid","trial_days":14,"published":False,"max_parcels":50,"max_lots":100,"max_roles":5}
    assert c.post(BASE+"plans/",{**data,"annual_xof":0},format="json").status_code == 400
    assert c.post(BASE+"plans/",{**data,"pricing_kind":"free"},format="json").status_code == 400
    assert c.post(BASE+"plans/",{**data,"max_roles":3},format="json").status_code == 400
    r=c.post(BASE+"plans/",data,format="json")
    assert r.status_code == 201
    p=Plan.objects.get(pk=r.json()["id"])
    public=APIClient()
    assert public.get(BASE+"public/plans/").json()["count"] == 0
    assert public.get(BASE+"plans/").status_code == 403
    assert assign(c,org,p).status_code == 200
    assert c.patch(BASE+f"plans/{p.pk}/",{"published":True},format="json").status_code == 200
    offers=public.get(BASE+"public/plans/").json()["items"]
    assert len(offers)==1
    assert offers[0]["annual_xof"]==110000
    assert offers[0]["max_parcels"]==50
    assert "founder" not in offers[0]
    assert c.patch(BASE+f"plans/{p.pk}/",{"active":False},format="json").status_code == 200
    assert public.get(BASE+"public/plans/").json()["count"]==0


def test_free_and_quote_prices(setup):
    c, _, _ = setup
    for kind in ("free","quote"):
        r=c.post(BASE+"plans/",{"name":kind,"monthly_xof":0,"pricing_kind":kind,"trial_days":0,"published":True},format="json")
        assert r.status_code == 201
        assert r.json()["pricing_kind"] == kind
        assert r.json()["annual_xof"] is None
    assert APIClient().get(BASE+"public/plans/").json()["count"] == 2


def test_role_quota_counts_four_initial_roles(setup):
    c, founder, org = setup
    p=Plan.objects.create(name="Limité",monthly_xof=1000,max_roles=5)
    assert assign(c,org,p).status_code == 200
    director=client(founder)
    url=f"/api/v1/organizations/{org.pk}/roles/"
    assert org.roles.count()==4
    assert director.post(url,{"name":"Terrain","permissions":["property.view"]},format="json").status_code==201
    assert director.post(url,{"name":"Autre","permissions":[]},format="json").status_code==400
    assert org.roles.count()==5
    smaller=Plan.objects.create(name="Quatre",monthly_xof=1000,max_roles=4)
    assert assign(c,org,smaller).status_code==400
    assert director.get(BASE+f"my/{org.pk}/plan/").json()["used_roles"]==5


def test_commercial_access_falls_back_to_free_on_expiry_or_future_start(setup):
    c, founder, org = setup
    free = Plan.objects.create(name="Free access", pricing_kind="free", monthly_xof=0, published=True, modules=["property"], max_agents=0)
    paid = Plan.objects.create(name="Paid access", monthly_xof=12500, published=True, modules=["property", "rental", "finance"])
    member = org.memberships.get(user=founder)
    assert "property.view" in permission_codes(member)
    assert "rent.collect" not in permission_codes(member)
    assert assign(c, org, paid).status_code == 200
    assert "rent.collect" in permission_codes(member)
    today = timezone.localdate()
    Subscription.objects.filter(organization=org).update(starts_on=today-timedelta(days=5), ends_on=today-timedelta(days=1))
    assert "rent.collect" not in permission_codes(member)
    assert "property.view" in permission_codes(member)
    response = client(founder).get(BASE+f"my/{org.pk}/plan/").json()
    assert response["effective_plan"]["id"] == free.pk
    assert response["subscription"]["status"] == "expired"
    Subscription.objects.filter(organization=org).update(starts_on=today+timedelta(days=1), ends_on=today+timedelta(days=30))
    assert "rent.collect" not in permission_codes(member)
    assert "role.manage" in permission_codes(member)
    free.active = False
    free.save(update_fields=["active"])
    assert "property.view" not in permission_codes(member)


def test_admin_price_only_update_preserves_assigned_plan_and_dates(setup):
    c, founder, org = setup
    p = Plan.objects.create(name="Tarif modifiable", monthly_xof=25000, annual_xof=250000, published=True, modules=["property"], max_agents=2)
    assert assign(c,org,p).status_code == 200
    original = Subscription.objects.get(organization=org)
    response = c.patch(BASE+f"plans/{p.pk}/",{"monthly_xof":30000,"annual_xof":300000},format="json")
    assert response.status_code == 200,response.content
    p.refresh_from_db()
    original.refresh_from_db()
    assert (p.monthly_xof,p.annual_xof)==(30000,300000)
    assert p.modules==["property"] and p.max_agents==2
    assert original.plan_id==p.pk
    assert original.ends_on==timezone.localdate()+timedelta(days=30)
    assert c.patch(BASE+f"plans/{p.pk}/",{"monthly_xof":0},format="json").status_code==400
    assert client(founder).patch(BASE+f"plans/{p.pk}/",{"monthly_xof":1},format="json").status_code==403
