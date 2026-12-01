from datetime import timedelta
from unittest.mock import patch
import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient
from organizations.models import Membership, AuditLog
from organizations.services import provision_organization
from platformops.models import Plan, Subscription
from properties.models import Property
from .models import Client, Ownership, Mandate
from .services import usage

pytestmark=pytest.mark.django_db
User=get_user_model()
PASSWORD="Secure-demo-password-926!"

def session(user,verified=True):
    c=APIClient();c.force_login(user)
    s=c.session;s["mfa_verified"]=verified;s.save()
    return c

@pytest.fixture
def setup():
    user=User.objects.create_user(username="agency07",account_type="agency",password=PASSWORD)
    other=User.objects.create_user(username="other07",account_type="agency",password=PASSWORD)
    org=provision_organization(user);outside=provision_organization(other)
    p=Property.objects.create(organization=org,branch=org.branches.get(is_main=True),name="Villa",kind="villa",region="Bamako",city="Bamako")
    return user,org,other,outside,p

def base(org):
    return f"/api/v1/clients/{org.pk}/"

def person(c,org,role="landlord",**kwargs):
    r=c.post(base(org)+role+"/",{"kind":"person","first_name":"Moussa","last_name":"Traoré",**kwargs},format="json")
    assert r.status_code==201,r.json()
    return r.json()

def set_plan(org,**kwargs):
    p=Plan.objects.create(name="P07",monthly_xof=5000,**kwargs)
    now=timezone.localdate()
    Subscription.objects.create(organization=org,plan=p,starts_on=now,ends_on=now+timedelta(days=30))

def test_dual_relation_and_homonyms(setup):
    user,org,_,_,_=setup;c=session(user)
    set_plan(org,max_clients=2)
    a=person(c,org);b=person(c,org)
    assert a["reference"]!=b["reference"]
    assert c.post(base(org)+"landlord/",{"kind":"person","first_name":"M","last_name":"T"},format="json").status_code==400
    r=c.post(base(org)+f"landlord/{a['id']}/role/",{"role":"tenant","confirmed":True},format="json")
    assert r.status_code==200
    assert r.json()["reference"]==a["reference"]
    assert c.get(base(org)+"tenant/").json()["count"]==1
    assert usage(org)["max_clients"]==2

def test_private_data_and_assignment(setup):
    user,org,other,outside,_=setup;c=session(user)
    a=person(c,org,"tenant",identity_number="PRIVATE-TEST")
    path=base(org)+f"tenant/{a['id']}/"
    assert session(other).get(path).status_code==404
    assert session(user,False).get(path).status_code==403
    e=User.objects.create_user(username="agent07",password=PASSWORD)
    member=Membership.objects.create(organization=org,user=e)
    member.roles.add(org.roles.get(name="Agent de recouvrement"))
    agent=session(e)
    assert agent.get(path).status_code==404
    assert c.patch(path+"assign/",{"member_ids":[member.pk]},format="json").status_code==200
    r=agent.get(path)
    assert r.status_code==200 and "identity_number" not in r.json()
    assert agent.get(path+"documents/").status_code==403
    assert agent.patch(path,{"phone":"+22370000000"},format="json").status_code==403
    assert c.patch(path+"assign/",{"member_ids":[outside.memberships.get().pk]},format="json").status_code==400
    assert c.get(path).json()["identity_number"]=="PRIVATE-TEST"
    assert "identity_number" not in c.get(base(org)+"tenant/").json()["items"][0]

def test_mandate_lifecycle_and_quotas(setup):
    user,org,other,outside,p=setup;c=session(user)
    set_plan(org,max_contracts=2)
    a=person(c,org)
    url=base(org)+"ownerships/"
    b=person(session(other),outside)
    assert c.post(url,{"client_id":b["id"],"property_id":p.pk},format="json").status_code==404
    o=c.post(url,{"client_id":a["id"],"property_id":p.pk},format="json")
    assert o.status_code==201
    assert c.post(url,{"client_id":a["id"],"property_id":p.pk},format="json").status_code==400
    url=base(org)+"mandates/"
    body={"ownership_id":o.json()["id"],"starts_on":str(timezone.localdate()),"commission_kind":"percent","commission_value":"10"}
    assert c.post(url,{**body,"commission_value":"101"},format="json").status_code==400
    a=c.post(url,body,format="json");b=c.post(url,body,format="json")
    assert a.status_code==201 and b.status_code==201
    assert c.post(url,body,format="json").status_code==400
    one=url+str(a.json()["id"])+"/";two=url+str(b.json()["id"])+"/"
    assert c.post(one+"transition/",{"action":"activate"},format="json").status_code==200
    assert c.post(two+"transition/",{"action":"activate"},format="json").status_code==400
    assert c.patch(one,{"commission_value":"15"},format="json").status_code==400
    assert c.post(one+"transition/",{"action":"end","reason":""},format="json").status_code==400
    assert c.post(one+"transition/",{"action":"end","reason":"Fin convenue"},format="json").status_code==200
    assert c.post(two+"transition/",{"action":"activate"},format="json").status_code==200
    assert AuditLog.objects.filter(organization=org,action="mandate.active").count()==2

def test_documents_and_module(setup):
    user,org,other,_,_=setup;c=session(user)
    set_plan(org,max_documents=1,modules=["rental"])
    assert c.get(base(org)+"landlord/").status_code==403
    a=person(c,org,"tenant")
    path=base(org)+f"tenant/{a['id']}/documents/"
    with patch("clients.views.rate_allowed",return_value=True):
        assert c.post(path,{"label":"test","file":SimpleUploadedFile("bad.txt",b"not pdf")},format="multipart").status_code==400
        r=c.post(path,{"label":"Pièce test","file":SimpleUploadedFile("test.pdf",b"%PDF-1.4\n%%EOF")},format="multipart")
        assert r.status_code==201
        assert c.post(path,{"label":"autre","file":SimpleUploadedFile("b.pdf",b"%PDF-1.4\nother")},format="multipart").status_code==400
    url=path+str(r.json()["id"])+"/"
    assert session(other).get(url).status_code==404
    d=c.get(url)
    assert d.status_code==200 and "attachment" in d["Content-Disposition"] and "no-store" in d["Cache-Control"]
    assert c.delete(url).status_code==204
    assert usage(org)["max_documents"]==0

def test_independent_owner_has_tenants_not_mandates(setup):
    owner=User.objects.create_user(username="owner07",account_type="owner",password=PASSWORD)
    org=provision_organization(owner);c=session(owner)
    assert c.get(base(org)+"landlord/").status_code==403
    assert c.get(base(org)+"mandates/").status_code==403
    assert person(c,org,"tenant")["is_tenant"]


def test_separate_directories_and_remove_mistaken_role(setup):
    user,org,other,_,_=setup;c=session(user)
    a=person(c,org,"tenant")
    assert a["is_tenant"] and not a["is_landlord"]
    assert c.get(base(org)+"landlord/").json()["count"]==0
    path=base(org)+f"tenant/{a['id']}/role/"
    assert c.post(path,{"role":"landlord","action":"add"},format="json").status_code==400
    assert c.get(base(org)+"landlord/").json()["count"]==0
    assert c.post(path,{"role":"landlord","action":"add","confirmed":True},format="json").status_code==200
    assert c.get(base(org)+"landlord/").json()["count"]==1
    assert c.post(path,{"role":"landlord","action":"remove"},format="json").status_code==400
    assert session(other).post(path,{"role":"landlord","action":"remove","reason":"Erreur"},format="json").status_code==404
    r=c.post(path,{"role":"landlord","action":"remove","reason":"Ajout par erreur"},format="json")
    assert r.status_code==200 and r.json()["reference"]==a["reference"]
    assert r.json()["is_tenant"] and not r.json()["is_landlord"]
    assert c.get(base(org)+"landlord/").json()["count"]==0
    assert c.get(base(org)+"tenant/").json()["count"]==1
    assert c.post(path,{"role":"tenant","action":"remove","reason":"Erreur"},format="json").status_code==400
    assert AuditLog.objects.filter(organization=org,action="client.role_removed").count()==1

def test_cannot_remove_role_with_linked_property_or_lease(setup):
    from leases.models import Lease
    user,org,_,_,p=setup;c=session(user)
    a=person(c,org)
    path=base(org)+f"landlord/{a['id']}/role/"
    assert c.post(path,{"role":"tenant","confirmed":True},format="json").status_code==200
    assert c.post(base(org)+"ownerships/",{"client_id":a["id"],"property_id":p.pk},format="json").status_code==201
    assert c.post(path,{"role":"landlord","action":"remove","reason":"Erreur"},format="json").status_code==400
    Lease.objects.create(organization=org,tenant_id=a["id"],property=p,starts_on=timezone.localdate(),rent_xof=35000)
    assert c.post(path,{"role":"tenant","action":"remove","reason":"Erreur"},format="json").status_code==400
    assert Client.objects.filter(pk=a["id"],is_landlord=True,is_tenant=True).exists()
