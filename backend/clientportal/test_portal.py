import uuid
from datetime import timedelta
import pytest
from django.utils import timezone
from clients.test_clients import setup,session,User,PASSWORD,set_plan
from clients.models import Client,Ownership
from leases.models import Lease
from rentals.models import RentDue,Operation as RentOperation
from sales.models import Sale,Installment,Operation as SaleOperation
from payouts.models import Share,Payout
from operations.models import WorkItem
from cashbook.models import Entry
from .models import AccessGrant,MaintenanceRequest

pytestmark=pytest.mark.django_db
ROOT="/api/v1/client-portal/"
@pytest.fixture(autouse=True)
def allow_rate(monkeypatch):
    monkeypatch.setattr("clientportal.views.rate_allowed",lambda *args,**kwargs:True)

def person(org,**roles):
    return Client.objects.create(organization=org,first_name="Moussa",last_name="Test",phone="+22370000000",**roles)
def user(username):
    return User.objects.create_user(username=username,display_name=username,password=PASSWORD)
def manage(c,org,client,action,**extra):
    return c.post(ROOT+f"manage/{org.pk}/{client.pk}/",{"action":action,"confirmed":True,**extra},format="json")
def issue(c,org,client):
    r=manage(c,org,client,"issue");assert r.status_code==201,r.json()
    return r.json()
def claim(c,token):
    return c.post(ROOT+"claim/",{"token":token},format="json")
def bind(c,org,client,account):
    d=issue(c,org,client);cc=session(account)
    assert claim(cc,d["token"]).status_code==200
    r=manage(c,org,client,"approve",grant_id=d["id"]);assert r.status_code==200,r.json()
    return cc,d["id"]
def url(g,role,section): return ROOT+f"{g}/{role}/{section}/"
def lease(org,p,c,**extra):
    return Lease.objects.create(organization=org,property=p,tenant=c,starts_on=timezone.localdate(),rent_xof=150000,status="active",**extra)

def test_link_requires_explicit_approval_and_revocation(setup):
    director,org,other,outside,p=setup;dc=session(director);c=person(org,is_tenant=True,is_buyer=True)
    account=user("client15");cc=session(account);attacker=session(user("outside15"))
    d=issue(dc,org,c);gid=d["id"];g=AccessGrant.objects.get(pk=gid)
    assert d["token"]!=g.token_digest and len(g.token_digest)==64
    assert manage(dc,org,c,"approve",grant_id=gid).status_code==400
    assert claim(cc,d["token"]).status_code==200
    assert claim(attacker,d["token"]).status_code==400
    pending=cc.get(ROOT+"links/").json()["items"][0]
    assert pending["roles"]==[] and pending["reference"]=="" and pending["client"]=="Demande en attente"
    assert cc.get(url(gid,"tenant","overview")).status_code==404
    assert session(other).get(ROOT+f"manage/{org.pk}/{c.pk}/").status_code==404
    assert manage(dc,org,c,"approve",grant_id=gid).status_code==200
    assert set(cc.get(ROOT+"links/").json()["items"][0]["roles"])=={"tenant","buyer"}
    assert cc.get(url(gid,"tenant","overview")).status_code==200
    assert attacker.get(url(gid,"tenant","overview")).status_code==404
    assert cc.get(url(gid,"seller","overview")).status_code==404
    assert manage(dc,org,c,"issue").status_code==400
    assert manage(dc,org,c,"revoke",grant_id=gid,reason="Retrait demandé").status_code==200
    assert cc.get(url(gid,"tenant","overview")).status_code==404
    assert cc.get(ROOT+"links/").json()["count"]==0

def test_expired_code_and_cross_organization_account(setup):
    director,org,other,outside,p=setup;dc=session(director);c=person(org,is_tenant=True)
    account=user("multi15");cc=session(account)
    d=issue(dc,org,c)
    AccessGrant.objects.filter(pk=d["id"]).update(expires_at=timezone.now()-timedelta(seconds=1))
    assert claim(cc,d["token"]).status_code==400
    cc,gid=bind(dc,org,c,account)
    second=person(outside,is_buyer=True)
    cc,gid2=bind(session(other),outside,second,account)
    assert cc.get(ROOT+"links/").json()["count"]==2
    assert cc.get(url(gid2,"tenant","overview")).status_code==404
    assert cc.get(url(gid,"buyer","overview")).status_code==404

def test_tenant_only_own_bail_dues_and_documents(setup):
    director,org,other,outside,p=setup;dc=session(director);c=person(org,is_tenant=True)
    l=lease(org,p,c);foreign=person(org,is_tenant=True)
    from properties.models import Property
    p2=Property.objects.create(organization=org,branch=p.branch,name="SECRET AUTRE LOGEMENT",kind="villa",city="Bamako",region="Bamako")
    l2=lease(org,p2,foreign)
    today=timezone.localdate()
    d=RentDue.objects.create(lease=l,period=today.replace(day=1),due_on=today+timedelta(days=2),amount=150000)
    RentDue.objects.create(lease=l2,period=today.replace(day=1),due_on=today,amount=950000)
    o=RentOperation.objects.create(lease=l,due=d,kind="rent",amount=50000,method="om",actor=director,request_key=uuid.uuid4(),note="NOTE INTERNE")
    o2=RentOperation.objects.create(lease=l2,kind="deposit",amount=95000,method="om",actor=director,request_key=uuid.uuid4())
    cc,gid=bind(dc,org,c,user("tenant15"))
    summary=cc.get(url(gid,"tenant","overview")).json()
    assert summary["value"]=="100 000 FCFA" and summary["headline"]=="Prochain loyer"
    assert cc.get(url(gid,"tenant","dues")).json()["count"]==1
    assert cc.get(url(gid,"tenant","leases")).json()["count"]==1
    assert cc.get(url(gid,"tenant","receipts")).json()["count"]==1
    r=cc.get(url(gid,"tenant",f"documents/rent/{o.pk}"));assert r.status_code==200 and b"NOTE INTERNE" not in r.content
    assert cc.get(url(gid,"tenant",f"documents/rent/{o2.pk}")).status_code==404
    assert cc.get(url(gid,"tenant",f"documents/lease/{l.pk}")).status_code==200
    assert cc.get(url(gid,"tenant",f"documents/lease/{l2.pk}")).status_code==404
    assert cc.get(f"/api/v1/rentals/{org.pk}/leases/").status_code==404
    assert cc.post(url(gid,"tenant","dues"),{},format="json").status_code==405

def test_maintenance_request_is_scoped_and_idempotent(setup):
    director,org,other,outside,p=setup;dc=session(director);c=person(org,is_tenant=True);l=lease(org,p,c)
    cc,gid=bind(dc,org,c,user("repair15"))
    key=str(uuid.uuid4());path=ROOT+f"{gid}/maintenance/"
    d={"request_key":key,"lease_id":l.pk,"title":"Fuite d’eau","description":"Robinet endommagé"}
    assert cc.post(path,{**d,"lease_id":99999},format="json").status_code==404
    r=cc.post(path,d,format="json");assert r.status_code==201,r.json()
    assert cc.post(path,d,format="json").status_code==200
    assert cc.post(path,{**d,"title":"Autre"},format="json").status_code==400
    assert MaintenanceRequest.objects.count()==1 and Entry.objects.count()==0
    w=WorkItem.objects.get();assert w.property_id==p.pk and w.kind=="maintenance" and w.estimate_xof==0
    assert dc.get(f"/api/v1/operations/{org.pk}/maintenance/").json()["count"]==1
    assert cc.get(url(gid,"tenant","maintenance")).json()["items"][0]["subtitle"]=="Signalée"
    w.state="in_progress";w.result="NOTE TECHNICIEN PRIVÉE";w.save()
    data=cc.get(url(gid,"tenant","maintenance")).json()
    assert data["items"][0]["subtitle"]=="En intervention" and "NOTE TECHNICIEN" not in str(data)
    l.status="ended";l.save()
    assert cc.post(path,{**d,"request_key":str(uuid.uuid4())},format="json").status_code==404

def test_buyer_seller_roles_and_documents(setup):
    director,org,other,outside,p=setup;dc=session(director)
    buyer=person(org,is_buyer=True);seller=person(org,is_seller=True)
    s=Sale.objects.create(organization=org,branch=p.branch,property=p,buyer=buyer,seller=seller,request_key=uuid.uuid4(),price_xof=1000000,commission_value=5,actor=director,snapshot={"asset":"Villa","asset_reference":str(p.reference),"buyer":"Acheteur","seller":"Vendeur","buyer_reference":str(buyer.reference),"seller_reference":str(seller.reference),"organization":org.name})
    Installment.objects.create(sale=s,number=1,due_on=timezone.localdate(),amount=1000000)
    payment=SaleOperation.objects.create(sale=s,kind="payment",method="om",amount=300000,actor=director,request_key=uuid.uuid4())
    remit=SaleOperation.objects.create(sale=s,kind="remit",method="om",amount=100000,actor=director,request_key=uuid.uuid4())
    bc,bg=bind(dc,org,buyer,user("buyer15"));sc,sg=bind(dc,org,seller,user("seller15"))
    assert bc.get(url(bg,"buyer","overview")).json()["value"]=="700 000 FCFA"
    assert sc.get(url(sg,"seller","overview")).json()["value"]=="185 000 FCFA"
    assert bc.get(url(bg,"buyer","payments")).json()["items"][0]["id"]==payment.pk
    assert sc.get(url(sg,"seller","payments")).json()["items"][0]["id"]==remit.pk
    assert bc.get(url(bg,"buyer",f"documents/sale-operation/{remit.pk}")).status_code==404
    assert sc.get(url(sg,"seller",f"documents/sale-operation/{payment.pk}")).status_code==404
    assert bc.get(url(bg,"buyer",f"documents/sale/{s.pk}")).status_code==200
    assert bc.get(url(bg,"buyer",f"installments/{s.pk}")).json()["items"][0]["remaining"]==700000

def test_landlord_balance_and_own_records(setup):
    director,org,other,outside,p=setup;dc=session(director)
    landlord=person(org,is_landlord=True);tenant=person(org,is_tenant=True)
    Ownership.objects.create(client=landlord,property=p)
    l=lease(org,p,tenant)
    d=RentDue.objects.create(lease=l,period=timezone.localdate().replace(day=1),due_on=timezone.localdate(),amount=100000)
    o=RentOperation.objects.create(lease=l,due=d,kind="rent",amount=100000,method="om",actor=director,request_key=uuid.uuid4())
    Share.objects.create(operation=o,branch=p.branch,landlord=landlord,gross=100000,commission=5000,event_at=timezone.now())
    payout=Payout.objects.create(branch=p.branch,landlord=landlord,amount=25000,method="om",note="PRIVATE",actor=director,request_key=uuid.uuid4(),state="paid",paid_at=timezone.now())
    cc,gid=bind(dc,org,landlord,user("landlord15"))
    assert cc.get(url(gid,"landlord","overview")).json()["value"]=="70 000 FCFA"
    assert cc.get(url(gid,"landlord","properties")).json()["count"]==1
    assert cc.get(url(gid,"landlord","income")).json()["count"]==1
    assert cc.get(url(gid,"landlord","statements")).json()["count"]==1
    assert cc.get(url(gid,"landlord",f"documents/statement/{p.branch_id}")).status_code==200
    assert b"PRIVATE" not in cc.get(url(gid,"landlord",f"documents/payout/{payout.pk}")).content

def test_inactive_client_and_disabled_plan(setup):
    director,org,other,outside,p=setup;dc=session(director);c=person(org,is_tenant=True)
    cc,gid=bind(dc,org,c,user("inactive15"))
    r=dc.patch(f"/api/v1/clients/{org.pk}/tenant/{c.pk}/",{"active":False},format="json")
    assert r.status_code==200,r.json()
    assert AccessGrant.objects.get(pk=gid).state=="revoked"
    assert cc.get(url(gid,"tenant","overview")).status_code==404
    second=person(org,is_buyer=True)
    cc,gid2=bind(dc,org,second,user("plan15"))
    set_plan(org,modules=["property"])
    assert cc.get(url(gid2,"buyer","overview")).status_code==404


def test_claimed_code_survives_expiration_and_notifies_director(setup):
    director,org,other,outside,p=setup
    dc=session(director);c=person(org,is_tenant=True);cc=session(user("durable-code"))
    d=issue(dc,org,c)
    assert AccessGrant.objects.get(pk=d["id"]).expires_at > timezone.now()+timedelta(days=6)
    assert claim(cc,d["token"]).status_code==200
    AccessGrant.objects.filter(pk=d["id"]).update(expires_at=timezone.now()-timedelta(days=1))
    assert cc.get(ROOT+"links/").json()["count"]==1
    assert manage(dc,org,c,"issue").status_code==400
    assert dc.get(ROOT+f"manage/{org.pk}/{c.pk}/").json()["expired"] is False
    assert manage(dc,org,c,"approve",grant_id=d["id"]).status_code==200


def test_direct_request_requires_director_and_correct_tenant(setup):
    from .models import LinkRequest
    from notifications.models import Notification
    director,org,other,outside,p=setup
    dc=session(director);foreign=session(other)
    c=person(org,is_tenant=True);alien=person(outside,is_tenant=True);landlord=person(org,is_landlord=True)
    account=user("direct-client");cc=session(account)
    payload={"agency_code":str(org.pk),"message":"Porte 1"}
    assert cc.post(ROOT+"requests/",payload,format="json").status_code==201
    assert cc.post(ROOT+"requests/",payload,format="json").status_code==200
    item=LinkRequest.objects.get(user=account)
    assert item.state=="pending" and item.grant_id is None
    assert Notification.objects.filter(recipient=director,event_key=f"portal-request:{item.pk}").exists()
    assert cc.get(ROOT+"links/").json()["count"]==0
    assert cc.get(ROOT+"requests/").json()["items"][0]["state"]=="pending"
    assert "account" not in cc.get(ROOT+"requests/").json()["items"][0]
    target=ROOT+f"requests/{org.pk}/{item.pk}/"
    assert foreign.get(ROOT+f"requests/{org.pk}/").status_code==404
    assert cc.get(ROOT+f"requests/{org.pk}/").status_code==404
    assert foreign.post(target,{"action":"approve","client_id":c.pk,"confirmed":True},format="json").status_code==404
    assert dc.get(ROOT+f"requests/{org.pk}/").json()["count"]==1
    for invalid in (alien,landlord):
        assert dc.post(target,{"action":"approve","client_id":invalid.pk,"confirmed":True},format="json").status_code==400
    assert dc.post(target,{"action":"approve","client_id":c.pk,"confirmed":False},format="json").status_code==400
    assert dc.post(target,{"action":"approve","client_id":c.pk,"confirmed":True},format="json").status_code==200
    item.refresh_from_db()
    assert item.state=="approved" and item.grant.user_id==account.pk and item.grant.client_id==c.pk
    assert cc.get(url(item.grant_id,"tenant","overview")).status_code==200
    assert dc.get(ROOT+f"requests/{org.pk}/").json()["count"]==0
    assert session(user("unrelated-direct")).get(ROOT+"requests/").json()["count"]==0
    assert manage(dc,org,c,"revoke",grant_id=item.grant_id,reason="Test").status_code==200
    assert cc.get(ROOT+"requests/").json()["items"][0]["state"]=="revoked"


def test_direct_request_cannot_replace_other_active_account(setup):
    from .models import LinkRequest
    director,org,other,outside,p=setup;dc=session(director)
    c=person(org,is_tenant=True);original,gid=bind(dc,org,c,user("existing-direct"))
    applicant=user("second-direct");cc=session(applicant)
    assert cc.post(ROOT+"requests/",{"agency_code":str(org.pk)},format="json").status_code==201
    item=LinkRequest.objects.get(user=applicant)
    target=ROOT+f"requests/{org.pk}/{item.pk}/"
    assert dc.post(target,{"action":"approve","client_id":c.pk,"confirmed":True},format="json").status_code==400
    assert original.get(url(gid,"tenant","overview")).status_code==200
    assert dc.post(target,{"action":"reject","confirmed":True},format="json").status_code==200
    assert cc.get(ROOT+"requests/").json()["items"][0]["state"]=="rejected"
    assert cc.get(ROOT+"links/").json()["count"]==0
