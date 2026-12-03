from datetime import date
import uuid
import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from organizations.services import provision_organization
from organizations.models import Membership
from properties.models import Property
from clients.models import Client
from leases.models import Lease
from .models import RentDue,Operation
from .services import generate,totals
from .tasks import generate_monthly

pytestmark=pytest.mark.django_db
User=get_user_model()
PASSWORD="Secure-demo-password-926!"
def session(user,verified=True):
    c=APIClient();c.force_login(user)
    s=c.session;s["mfa_verified"]=verified;s.save()
    return c

@pytest.fixture
def setup():
    user=User.objects.create_user(username="owner09",account_type="owner",password=PASSWORD)
    other=User.objects.create_user(username="other09",account_type="owner",password=PASSWORD)
    org=provision_organization(user);outside=provision_organization(other)
    p=Property.objects.create(organization=org,branch=org.branches.get(),name="Boutique",kind="shop",city="Bamako",region="Bamako",status="occupied")
    tenant=Client.objects.create(organization=org,is_tenant=True,first_name="Test",last_name="Locataire")
    l=Lease.objects.create(organization=org,property=p,tenant=tenant,starts_on=timezone.localdate().replace(day=1),rent_xof=35000,deposit_xof=35000,advance_xof=70000,due_day=5,status="active")
    generate(l)
    return user,org,other,outside,l

def base(org):
    return f"/api/v1/rentals/{org.pk}/"

def op(c,org,l,kind,amount,**extra):
    return c.post(base(org)+f"leases/{l.pk}/operations/",{"kind":kind,"amount":amount,"method":"internal" if kind in ("apply","retain_deposit") else "cash","request_key":str(uuid.uuid4()),**extra},format="json")

def void(c,org,o):
    return c.post(base(org)+f"operations/{o}/reverse/",{"reason":"Correction test"},format="json")

def test_month_generation_clamps_and_is_idempotent(setup):
    _,_,_,_,l=setup
    l.rent_dues.all().delete()
    l.starts_on=date(2024,1,31);l.ends_on=date(2024,3,20);l.due_day=31;l.save()
    assert generate(l,date(2024,4,1))==3
    assert generate(l,date(2024,4,1))==0
    assert list(l.rent_dues.order_by("period").values_list("due_on",flat=True))==[date(2024,1,31),date(2024,2,29),date(2024,3,20)]
    assert all(x.amount==35000 for x in l.rent_dues.all())

def test_partial_payment_retry_and_reversal(setup):
    user,org,_,_,l=setup;c=session(user);due=l.rent_dues.get()
    key=str(uuid.uuid4())
    a=op(c,org,l,"rent",17500,due_id=due.pk,request_key=key)
    assert a.status_code==201,a.json()
    retry=op(c,org,l,"rent",17500,due_id=due.pk,request_key=key)
    assert retry.status_code==200 and retry.json()["id"]==a.json()["id"]
    assert op(c,org,l,"rent",18000,due_id=due.pk,request_key=key).status_code==400
    assert op(c,org,l,"rent",18000,due_id=due.pk).status_code==400
    assert c.get(base(org)+"summary/").json()=={"expected":35000,"paid":17500,"remaining":17500,"late":17500 if due.due_on<timezone.localdate() else 0}
    assert c.get(base(org)+"dues/?status=partial").json()["items"][0]["remaining"]==17500
    b=op(c,org,l,"rent",17500,due_id=due.pk)
    assert b.status_code==201
    assert c.get(base(org)+"dues/?status=paid").json()["count"]==1
    assert void(c,org,a.json()["id"]).status_code==200
    assert void(c,org,a.json()["id"]).status_code==400
    assert Operation.objects.count()==2
    assert c.get(base(org)+"summary/").json()["remaining"]==17500

def test_advance_and_deposit_separated(setup):
    user,org,_,_,l=setup;c=session(user);due=l.rent_dues.get()
    advance=op(c,org,l,"advance",70000)
    assert advance.status_code==201
    deposit=op(c,org,l,"deposit",35000)
    assert deposit.status_code==201
    assert op(c,org,l,"deposit",1).status_code==400
    assert op(c,org,l,"apply",35000,due_id=due.pk,method="cash").status_code==400
    applied=op(c,org,l,"apply",35000,due_id=due.pk)
    assert applied.status_code==201,applied.json()
    assert totals(l)["advance_balance"]==35000 and totals(l)["deposit_balance"]==35000
    assert void(c,org,advance.json()["id"]).status_code==400
    assert op(c,org,l,"refund_deposit",1000,note="Restitution").status_code==400
    l.status="ended";l.closed_on=timezone.localdate();l.save()
    assert op(c,org,l,"refund_deposit",20000,note="Restitution").status_code==201
    assert op(c,org,l,"retain_deposit",15001,note="Travaux").status_code==400
    assert op(c,org,l,"retain_deposit",15000,note="Travaux convenus").status_code==201
    assert totals(l)["deposit_balance"]==0
    assert void(c,org,deposit.json()["id"]).status_code==400
    assert void(c,org,applied.json()["id"]).status_code==200
    assert totals(l)["advance_balance"]==70000

def test_scope_permissions_and_receipt(setup):
    user,org,other,outside,l=setup;c=session(user);due=l.rent_dues.get()
    assert session(other).get(base(org)+"dues/").status_code==404
    assert session(user,False).get(base(org)+"dues/").status_code==403
    e=User.objects.create_user(username="collector09",password=PASSWORD)
    m=Membership.objects.create(organization=org,user=e)
    m.roles.add(org.roles.get(name="Agent de recouvrement"))
    agent=session(e)
    assert agent.get(base(org)+"dues/").json()["count"]==0
    assert op(agent,org,l,"rent",1000,due_id=due.pk).status_code==404
    l.tenant.members.add(m)
    a=op(agent,org,l,"rent",1000,due_id=due.pk,note="<script>test</script>")
    assert a.status_code==201
    assert void(agent,org,a.json()["id"]).status_code==403
    url=base(org)+f"operations/{a.json()['id']}/receipt/"
    res=agent.get(url+"?paper=a4")
    assert res.status_code==200 and b"size:A4 portrait" in res.content
    assert b"&lt;script&gt;" in res.content and b"<script>" not in res.content
    assert "no-store" in res["Cache-Control"]
    assert session(other).get(url+"?paper=a4").status_code==404
    assert session(user,False).get(url+"?paper=a4").status_code==403
    for suffix,css in [("",b"size:A5 portrait"),("?paper=a5",b"size:A5 portrait"),("?paper=compact",b"size:80mm 180mm")]:
        printed=c.get(url+suffix)
        assert printed.status_code==200 and css in printed.content
    assert c.get(url+"?paper=invalid").status_code==400
    l.tenant.members.remove(m)
    assert agent.get(url+"?paper=a4").status_code==404
    assert void(c,org,a.json()["id"]).status_code==200
    assert "ANNULÉ" in c.get(url+"?paper=a4").content.decode()

def test_scheduler_and_manual_sync(setup):
    user,org,_,_,l=setup;c=session(user)
    l.rent_dues.all().delete()
    generate_monthly.run()
    assert l.rent_dues.count()==1
    generate_monthly.run()
    assert l.rent_dues.count()==1
    assert c.post(base(org)+f"leases/{l.pk}/sync/",{},format="json").json()["generated"]==0

def test_period_filters_match_summary_and_dues(setup):
    user,org,other,_,l=setup;c=session(user)
    l.rent_dues.all().delete()
    first=RentDue.objects.create(lease=l,period=date(2024,1,1),due_on=date(2024,1,31),amount=35000)
    second=RentDue.objects.create(lease=l,period=date(2024,2,1),due_on=date(2024,2,29),amount=35000)
    assert op(c,org,l,"rent",17500,due_id=second.pk).status_code==201
    query="?start=2024-02-01&end=2024-02-29"
    assert c.get(base(org)+"dues/"+query).json()["items"][0]["id"]==second.pk
    assert c.get(base(org)+"dues/"+query).json()["count"]==1
    assert c.get(base(org)+"summary/"+query).json()=={"expected":35000,"paid":17500,"remaining":17500,"late":17500}
    assert c.get(base(org)+"summary/?start=2024-01-01&end=2024-12-31").json()["expected"]==70000
    assert c.get(base(org)+"dues/?start=2024-01-31&end=2024-01-31").json()["items"][0]["id"]==first.pk
    assert c.get(base(org)+"summary/"+query+"&q=inexistant").json()=={"expected":0,"paid":0,"remaining":0,"late":0}
    assert session(other).get(base(org)+"summary/"+query).status_code==404
    for suffix in ("?start=2024-02-01","?start=2024-02-30&end=2024-03-01","?start=2024-03-01&end=2024-02-01"):
        assert c.get(base(org)+"dues/"+suffix).status_code==400
        assert c.get(base(org)+"summary/"+suffix).status_code==400

def test_account_breakdown_excludes_voids_and_is_not_period_filtered(setup):
    user,org,_,_,l=setup;c=session(user);due=l.rent_dues.get()
    assert op(c,org,l,"deposit",17500).status_code==201
    assert op(c,org,l,"advance",70000).status_code==201
    assert op(c,org,l,"apply",17500,due_id=due.pk).status_code==201
    assert op(c,org,l,"refund_advance",10000,note="Restitution").status_code==201
    extra=op(c,org,l,"advance",5000)
    assert extra.status_code==201
    assert void(c,org,extra.json()["id"]).status_code==200
    a=c.get(base(org)+"leases/?start=2024-01-01&end=2024-01-31").json()["items"][0]
    assert a["deposit_remaining"]==17500 and a["deposit_received"]==17500
    assert a["advance_received"]==70000 and a["advance_applied"]==17500
    assert a["advance_refunded"]==10000 and a["advance_balance"]==42500
    l.status="ended";l.closed_on=timezone.localdate();l.save()
    assert c.get(base(org)+"leases/").json()["items"][0]["deposit_remaining"]==0

def test_remaining_filter_includes_partial_but_not_paid(setup):
    user,org,other,outside,lease=setup
    c=session(user)
    due=lease.rent_dues.get()
    url=base(org)+"dues/?status=remaining"
    assert c.get(url).json()["count"]==1
    assert op(c,org,lease,"rent",10000,due_id=due.pk).status_code==201
    assert c.get(url).json()["items"][0]["remaining"]==25000
    assert op(c,org,lease,"rent",25000,due_id=due.pk).status_code==201
    assert c.get(url).json()["count"]==0
    assert session(other).get(url).status_code==404
