import uuid
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from zipfile import ZipFile
import pytest
from django.utils import timezone
from django.apps import apps
from django.db import connection
from types import SimpleNamespace
from importlib import import_module
from rentals.test_rentals import User,PASSWORD,session,op,void
from rentals.services import generate
from rentals.models import Operation,RentDue
from organizations.services import provision_organization
from organizations.models import Membership
from clients.models import Client,Ownership,Mandate
from properties.models import Property
from leases.models import Lease
from cashbook.models import Entry
from cashbook.services import balance
from .models import Share,Charge
from .services import owner_balance

pytestmark=pytest.mark.django_db

@pytest.fixture
def agency():
    user=User.objects.create_user(username="agency11",account_type="agency",password=PASSWORD)
    org=provision_organization(user);b=org.branches.get()
    landlord=Client.objects.create(organization=org,is_landlord=True,first_name="Bailleur",last_name="Test")
    tenant=Client.objects.create(organization=org,is_tenant=True,first_name="Locataire")
    prop=Property.objects.create(organization=org,branch=b,name="Boutique",kind="shop",city="Bamako",region="Bamako",status="occupied")
    own=Ownership.objects.create(client=landlord,property=prop)
    day=timezone.localdate().replace(day=1)
    m=Mandate.objects.create(organization=org,ownership=own,starts_on=day,commission_kind="percent",commission_value=Decimal("5"),status="active")
    l=Lease.objects.create(organization=org,property=prop,tenant=tenant,mandate=m,starts_on=day,rent_xof=35000,deposit_xof=35000,advance_xof=70000,due_day=1,status="active")
    generate(l)
    return user,org,b,landlord,l,m

def base(org): return f"/api/v1/payouts/{org.pk}/"
def cash_base(org): return f"/api/v1/cash/{org.pk}/"
def request_payout(c,org,b,l,amount,**extra):
    return c.post(base(org)+"requests/",{"branch_id":b.pk,"landlord_id":l.pk,"amount":amount,"request_key":str(uuid.uuid4()),"method":"cash","note":"Versement test",**extra},format="json")
def decide(c,org,p,action,reason="",confirmed=True):
    return c.post(base(org)+f"requests/{p}/decision/",{"action":action,"reason":reason,"confirmed":confirmed},format="json")
def opened(c,org,b,amount):
    return c.post(cash_base(org)+f"branches/{b.pk}/open/",{"count":amount},format="json")
def statement(c,org,b,l,query=""):
    return c.get(base(org)+f"branches/{b.pk}/landlords/{l.pk}/statement/"+query)

def test_percent_partial_advance_and_reversal(agency):
    user,org,b,landlord,l,m=agency;c=session(user);due=l.rent_dues.get()
    key=str(uuid.uuid4())
    r=op(c,org,l,"rent",17500,due_id=due.pk,request_key=key)
    assert r.status_code==201,r.json()
    assert op(c,org,l,"rent",17500,due_id=due.pk,request_key=key).status_code==200
    assert op(c,org,l,"deposit",35000).status_code==201
    assert op(c,org,l,"advance",70000).status_code==201
    assert Share.objects.count()==1
    assert op(c,org,l,"apply",17500,due_id=due.pk).status_code==201
    b1=owner_balance(b,landlord)
    assert b1["gross"]==35000 and b1["commission"]==1750 and b1["available"]==33250
    assert Entry.objects.count()==3 and balance(b,"cash")==122500
    assert void(c,org,r.json()["id"]).status_code==200
    b2=owner_balance(b,landlord)
    assert b2["gross"]==17500 and b2["commission"]==875 and b2["available"]==16625
    assert Share.objects.count()==3 and Entry.objects.count()==4
    overview=c.get(base(org)+"overview/").json()
    assert overview["period"]["commission"]==875 and overview["balance"]==16625

def test_fixed_monthly_commission_rounds_only_once(agency):
    user,org,b,landlord,l,m=agency;c=session(user);due=l.rent_dues.get()
    m.commission_kind="fixed";m.commission_value=Decimal("2000");m.save()
    a=op(c,org,l,"rent",3333,due_id=due.pk);assert a.status_code==201,a.json()
    b2=op(c,org,l,"rent",31667,due_id=due.pk);assert b2.status_code==201,b2.json()
    assert owner_balance(b,landlord)["commission"]==2000
    assert void(c,org,a.json()["id"]).status_code==200
    assert owner_balance(b,landlord)["commission"]==1810
    assert op(c,org,l,"rent",3333,due_id=due.pk).status_code==201
    assert owner_balance(b,landlord)["commission"]==2000

def test_payout_reservation_confirmation_and_cash_correction(agency):
    user,org,b,landlord,l,m=agency;c=session(user);due=l.rent_dues.get()
    assert op(c,org,l,"rent",35000,due_id=due.pk).status_code==201
    key=str(uuid.uuid4())
    p=request_payout(c,org,b,landlord,20000,request_key=key);assert p.status_code==201,p.json()
    pid=p.json()["id"]
    assert request_payout(c,org,b,landlord,20000,request_key=key).status_code==200
    assert request_payout(c,org,b,landlord,14000).status_code==400
    assert owner_balance(b,landlord)["available"]==13250 and balance(b,"cash")==35000
    assert decide(c,org,pid,"pay",confirmed=False).status_code==400
    assert decide(c,org,pid,"pay").status_code==400
    assert opened(c,org,b,35000).status_code==201
    assert decide(c,org,pid,"pay").status_code==200
    assert decide(c,org,pid,"pay").status_code==400
    assert balance(b,"cash")==15000 and owner_balance(b,landlord)["paid"]==20000
    j=c.get(cash_base(org)+"journal/").json()
    assert any(x["source"]=="payout" and x["amount"]==-20000 for x in j["items"])
    assert decide(c,org,pid,"reverse").status_code==400
    assert decide(c,org,pid,"reverse","Retour des fonds").status_code==200
    assert balance(b,"cash")==35000 and owner_balance(b,landlord)["available"]==33250
    assert Entry.objects.filter(payout_id=pid).count()==2
    receipt=c.get(base(org)+f"requests/{pid}/receipt/")
    assert receipt.status_code==200 and "ANNULÉ" in receipt.content.decode()

def test_payout_approval_rechecks_after_rent_correction(agency):
    user,org,b,landlord,l,m=agency;c=session(user);due=l.rent_dues.get()
    r=op(c,org,l,"rent",35000,due_id=due.pk);assert r.status_code==201
    p=request_payout(c,org,b,landlord,30000,method="bank");assert p.status_code==201
    assert void(c,org,r.json()["id"]).status_code==200
    assert decide(c,org,p.json()["id"],"pay").status_code==400
    assert decide(c,org,p.json()["id"],"reject","Loyer annulé").status_code==200
    assert owner_balance(b,landlord)["pending"]==0 and not Entry.objects.filter(payout__isnull=False).exists()

def test_scope_mfa_and_separation_of_duties(agency):
    user,org,b,landlord,l,m=agency;c=session(user);due=l.rent_dues.get()
    assert op(c,org,l,"rent",35000,due_id=due.pk).status_code==201
    outsider=User.objects.create_user(username="outside11",account_type="agency",password=PASSWORD);provision_organization(outsider)
    assert session(outsider).get(base(org)+"overview/").status_code==404
    assert session(user,False).get(base(org)+"overview/").status_code==403
    emp=User.objects.create_user(username="account11",password=PASSWORD)
    member=Membership.objects.create(organization=org,user=emp);member.roles.add(org.roles.get(name="Comptable"))
    ec=session(emp)
    assert ec.get(base(org)+"accounts/").json()["count"]==0
    assert request_payout(ec,org,b,landlord,1000).status_code==404
    b.members.add(member)
    assert ec.get(base(org)+"accounts/").json()["count"]==1
    p=request_payout(ec,org,b,landlord,1000);assert p.status_code==201
    assert decide(ec,org,p.json()["id"],"pay").status_code==403
    assert opened(c,org,b,35000).status_code==201
    assert decide(c,org,p.json()["id"],"pay").status_code==200

def test_expense_attribution_and_correction_do_not_double_cash(agency):
    user,org,b,landlord,l,m=agency;c=session(user);due=l.rent_dues.get()
    assert op(c,org,l,"rent",35000,due_id=due.pk).status_code==201
    assert opened(c,org,b,35000).status_code==201
    exp=c.post(cash_base(org)+f"branches/{b.pk}/manual/",{"request_key":str(uuid.uuid4()),"kind":"expense","method":"cash","category":"maintenance","amount":5000,"note":"Plomberie"},format="json")
    assert exp.status_code==201,exp.json()
    path=cash_base(org)+f"manual/{exp.json()['id']}/decision/"
    assert c.post(path,{"action":"approve"},format="json").status_code==200
    body={"expense_id":exp.json()["id"],"landlord_id":landlord.pk,"note":"Accord bailleur","confirmed":True}
    url=base(org)+f"branches/{b.pk}/charge/"
    r=c.post(url,body,format="json");assert r.status_code==201,r.json()
    assert c.post(url,body,format="json").status_code==200
    assert Charge.objects.count()==1 and balance(b,"cash")==30000
    assert owner_balance(b,landlord)["charges"]==5000
    assert c.post(path,{"action":"reverse","reason":"Erreur"},format="json").status_code==200
    assert owner_balance(b,landlord)["charges"]==0 and balance(b,"cash")==35000

def test_review_historical_import_and_safe_reports(agency):
    user,org,b,landlord,l,m=agency;c=session(user);due=l.rent_dues.get()
    old=Operation.objects.create(lease=l,due=due,request_key=uuid.uuid4(),kind="rent",amount=1000,method="cash",actor=user)
    migration=import_module("payouts.migrations.0002_backfill_shares")
    migration.forwards(apps,SimpleNamespace(connection=connection));migration.forwards(apps,SimpleNamespace(connection=connection))
    assert Share.objects.filter(operation=old).count()==1
    assert owner_balance(b,landlord)["commission"]==50
    l.property.name="=SUM(1,2) <script>test</script>";l.property.save()
    html=statement(c,org,b,landlord,"?export=print&paper=landscape")
    assert html.status_code==200 and b"&lt;script&gt;" in html.content and b"<script>" not in html.content
    excel=statement(c,org,b,landlord,"?export=xlsx")
    assert excel.status_code==200
    with ZipFile(BytesIO(excel.content)) as z:
        sheet=z.read("xl/worksheets/sheet1.xml")
        assert b't="inlineStr"' in sheet and b"=SUM(1,2)" in sheet and b"<f>" not in sheet
    l.mandate=None;l.save()
    past=due.period-timedelta(days=1)
    d=RentDue.objects.create(lease=l,period=past.replace(day=1),due_on=past,amount=35000)
    p=op(c,org,l,"rent",1000,due_id=d.pk);assert p.status_code==201,p.json()
    assert c.get(base(org)+"review/").json()["count"]==1
    assert owner_balance(b,landlord)["gross"]==1000
