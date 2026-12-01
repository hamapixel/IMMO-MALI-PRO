import uuid
from datetime import date,timedelta
from io import BytesIO
from zipfile import ZipFile
import pytest
from django.utils import timezone
from land.test_land import land_setup,parcel,reserve,session,User,PASSWORD,set_plan
from land.models import Parcel,Reservation
from clients.models import Client
from clients.services import usage
from organizations.services import provision_organization
from organizations.models import Membership,Role,Permission
from properties.models import Property,Unit
from cashbook.models import Entry
from cashbook.services import balance
from leases.models import Lease
from .models import Sale,Operation
from .services import payment_schedule,commission

pytestmark=pytest.mark.django_db
def base(org): return f"/api/v1/sales/{org.pk}/"
def land_base(org): return f"/api/v1/land/{org.pk}/"
def create(c,org,buyer,seller,**extra):
    d={"buyer_id":buyer.pk,"seller_id":seller.pk if seller else None,"request_key":str(uuid.uuid4()),"price_xof":2500000,"deposit":500000,"count":4,"first_due":str(timezone.localdate()+timedelta(days=30)),"commission_kind":"percent","commission_value":"5","authorization_reference":"Autorisation test","confirmed":True,**extra}
    return c.post(base(org)+"sales/",d,format="json")
def op(c,org,pk,kind,amount,**extra):
    return c.post(base(org)+f"sales/{pk}/operations/{kind}/",{"amount":amount,"method":"om","request_key":str(uuid.uuid4()),"confirmed":True,**extra},format="json")
def correct(c,org,pk,oid):
    return c.post(base(org)+f"sales/{pk}/operations/{oid}/reverse/",{"reason":"Correction vérifiée","confirmed":True},format="json")
def decide(c,org,pk,action,**extra):
    return c.post(base(org)+f"sales/{pk}/decision/{action}/",{"reason":"Contrôle effectué","confirmed":True,**extra},format="json")
def setup_sale(data,**extra):
    user,org,b,seller,buyer=data;c=session(user)
    p=parcel(c,org,b,seller);assert p.status_code==201,p.json()
    r=create(c,org,buyer,seller,parcel_id=p.json()["id"],**extra)
    assert r.status_code==201,r.json()
    return c,org,b,r.json(),p.json()["id"]

def test_schedule_rounding_and_month_end():
    rows=payment_schedule(1001,100,3,date(2024,1,31),date(2024,1,1))
    assert rows==[(date(2024,1,1),100),(date(2024,1,31),301),(date(2024,2,29),300),(date(2024,3,31),300)]
    assert sum(x[1] for x in rows)==1001

def test_reservation_conversion_contract_idempotency(land_setup):
    user,org,b,seller,buyer=land_setup;c=session(user)
    p=parcel(c,org,b,seller).json();r=reserve(c,org,p["id"],buyer).json()
    assert create(c,org,buyer,seller,parcel_id=p["id"]).status_code==400
    key=str(uuid.uuid4())
    args={"parcel_id":p["id"],"reservation_id":r["id"],"request_key":key}
    assert create(c,org,buyer,seller,price_xof=2000000,**args).status_code==400
    s=create(c,org,buyer,seller,**args);assert s.status_code==201,s.json()
    d=s.json();assert d["paid"]==0 and d["remaining"]==2500000 and sum(x["amount"] for x in d["installments"])==2500000
    assert create(c,org,buyer,seller,**args).status_code==200
    assert create(c,org,buyer,seller,terms="Différent",**args).status_code==400
    assert Sale.objects.count()==1 and Entry.objects.count()==0
    assert Parcel.objects.get(pk=p["id"]).status=="selling"
    assert Reservation.objects.get(pk=r["id"]).state=="converted"
    assert c.get(land_base(org)+f"reservations/{r['id']}/receipt/").status_code==200
    assert c.get(land_base(org)+"reservations/?state=converted").json()["count"]==1
    assert c.post(land_base(org)+f"reservations/{r['id']}/release/",{"action":"release","reason":"Test"},format="json").status_code==400
    assert c.patch(land_base(org)+f"parcels/{p['id']}/",{"price_xof":1},format="json").status_code==400
    assert c.post(land_base(org)+f"parcels/{p['id']}/status/",{"status":"available","reason":"Test"},format="json").status_code==400
    assert usage(org)["max_contracts"]==1

def test_payments_commission_and_cash_journal(land_setup):
    c,org,b,s,pid=setup_sale(land_setup);pk=s["id"];key=str(uuid.uuid4())
    assert op(c,org,pk,"payment",500000,method="cash").status_code==400
    assert Operation.objects.count()==0
    r=op(c,org,pk,"payment",500000,request_key=key);assert r.status_code==201,r.json()
    assert op(c,org,pk,"payment",500000,request_key=key).status_code==200
    assert op(c,org,pk,"payment",500001,request_key=key).status_code==400
    assert op(c,org,pk,"payment",2000001).status_code==400
    d=c.get(base(org)+f"sales/{pk}/").json()
    assert d["paid"]==500000 and d["remaining"]==2000000 and d["commission"]==25000 and d["seller_remaining"]==475000
    assert d["installments"][0]["remaining"]==0
    assert op(c,org,pk,"remit",475001).status_code==400
    r2=op(c,org,pk,"remit",200000);assert r2.status_code==201,r2.json()
    assert correct(c,org,pk,r.json()["id"]).status_code==400
    assert balance(b,"om")==300000
    assert correct(c,org,pk,r2.json()["id"]).status_code==200
    assert correct(c,org,pk,r.json()["id"]).status_code==200
    assert correct(c,org,pk,r.json()["id"]).status_code==400
    assert balance(b,"om")==0 and Entry.objects.filter(sale_operation__sale_id=pk).count()==4
    j=c.get(f"/api/v1/cash/{org.pk}/journal/?q=Parcelle").json()
    assert j["count"]==4 and all(x["source"]=="sale" for x in j["items"])
    assert decide(c,org,pk,"cancel").status_code==200
    assert Parcel.objects.get(pk=pid).status=="available"

def test_full_payment_and_formalities_are_separate(land_setup):
    c,org,b,s,pid=setup_sale(land_setup);pk=s["id"]
    assert decide(c,org,pk,"complete",formalities_reference="ACTE-1").status_code==400
    r=op(c,org,pk,"payment",2500000);assert r.status_code==201
    assert Parcel.objects.get(pk=pid).status=="selling"
    assert decide(c,org,pk,"cancel").status_code==400
    assert decide(c,org,pk,"complete").status_code==400
    assert decide(c,org,pk,"complete",formalities_reference="ACTE-1").status_code==200
    assert Parcel.objects.get(pk=pid).status=="sold"
    assert correct(c,org,pk,r.json()["id"]).status_code==400
    assert op(c,org,pk,"remit",2375000).status_code==201
    assert balance(b,"om")==125000

def test_fixed_commission_is_cumulative_and_exact(land_setup):
    c,org,b,s,pid=setup_sale(land_setup,price_xof=1003,deposit=0,count=3,commission_kind="fixed",commission_value="101");pk=s["id"]
    for amount in (334,334,335):
        assert op(c,org,pk,"payment",amount).status_code==201
    d=c.get(base(org)+f"sales/{pk}/").json()
    assert d["commission"]==101 and d["seller_remaining"]==902 and d["paid"]==1003

def test_built_property_and_unit_lock(land_setup):
    user,org,b,seller,buyer=land_setup;c=session(user)
    p=Property.objects.create(organization=org,branch=b,name="Villa",kind="villa",city="Bamako",region="Bamako",sale_xof=2500000)
    t=Client.objects.create(organization=org,is_tenant=True,first_name="Locataire",last_name="Test")
    l=Lease.objects.create(organization=org,property=p,tenant=t,starts_on=timezone.localdate(),rent_xof=10000,status="active")
    assert create(c,org,buyer,seller,property_id=p.pk).status_code==400
    l.status="ended";l.save(update_fields=["status"])
    s=create(c,org,buyer,seller,property_id=p.pk);assert s.status_code==201,s.json()
    p.refresh_from_db();assert p.status=="sale_locked"
    assert c.patch(f"/api/v1/properties/{org.pk}/{p.pk}/",{"status":"available"},format="json").status_code==400
    assert create(c,org,buyer,seller,property_id=p.pk).status_code==400
    parent=Property.objects.create(organization=org,branch=b,name="Immeuble",kind="building",city="Bamako",region="Bamako",container=True)
    u=Unit.objects.create(property=parent,name="Porte A",kind="apartment",sale_xof=2500000)
    assert create(c,org,buyer,seller,property_id=parent.pk).status_code==400
    r=create(c,org,buyer,seller,property_id=parent.pk,unit_id=u.pk)
    assert r.status_code==201,r.json()
    u.refresh_from_db();assert u.status=="sale_locked"
    assert c.patch(f"/api/v1/properties/{org.pk}/{parent.pk}/units/{u.pk}/",{"status":"available"},format="json").status_code==400
    assert decide(c,org,r.json()["id"],"cancel").status_code==200
    u.refresh_from_db();assert u.status=="available"

def test_sales_access_and_client_history(land_setup):
    user,org,b,seller,buyer=land_setup;c,_,_,s,pid=setup_sale(land_setup);pk=s["id"]
    other=User.objects.create_user(username="external13",account_type="agency",password=PASSWORD);provision_organization(other)
    assert session(other).get(base(org)+f"sales/{pk}/").status_code==404
    assert session(user,False).get(base(org)+"overview/").status_code==403
    emp=User.objects.create_user(username="read13",password=PASSWORD)
    m=Membership.objects.create(organization=org,user=emp)
    role=Role.objects.create(organization=org,name="Lecture vente")
    role.permissions.add(Permission.objects.get(code="land.view"));m.roles.add(role)
    ec=session(emp)
    assert ec.get(base(org)+f"sales/{pk}/").status_code==404
    b.members.add(m)
    assert ec.get(base(org)+f"sales/{pk}/").status_code==200
    assert op(ec,org,pk,"payment",1000).status_code==403
    path=f"/api/v1/clients/{org.pk}/buyer/{buyer.pk}/role/"
    assert c.post(path,{"role":"tenant","confirmed":True},format="json").status_code==200
    assert c.post(path,{"role":"buyer","action":"remove","reason":"Erreur"},format="json").status_code==400

def test_quota_and_direct_owner_sale(land_setup):
    user,org,b,seller,buyer=land_setup;c=session(user)
    set_plan(org,max_contracts=0)
    p=parcel(c,org,b,seller).json()
    assert create(c,org,buyer,seller,parcel_id=p["id"]).status_code==400
    owner=User.objects.create_user(username="owner13",account_type="owner",password=PASSWORD)
    independent=provision_organization(owner);branch=independent.branches.get();oc=session(owner)
    buy=Client.objects.create(organization=independent,is_buyer=True,first_name="Acheteur",last_name="Test")
    p=parcel(oc,independent,branch,None,authorization_reference="").json()
    r=create(oc,independent,buy,None,parcel_id=p["id"],commission_value="0",authorization_reference="")
    assert r.status_code==201,r.json()
    pk=r.json()["id"];assert op(oc,independent,pk,"payment",100000).status_code==201
    d=oc.get(base(independent)+f"sales/{pk}/").json()
    assert d["commission"]==0 and d["seller_remaining"]==0
    assert op(oc,independent,pk,"remit",1000).status_code==400

def test_receipts_and_exports_are_safe(land_setup):
    c,org,b,s,pid=setup_sale(land_setup,terms="<script>test</script>");pk=s["id"]
    r=op(c,org,pk,"payment",1000,note="=SUM(1,2) <script>test</script>")
    assert r.status_code==201
    contract=c.get(base(org)+f"sales/{pk}/contract/")
    assert contract.status_code==200 and b"&lt;script&gt;" in contract.content and b"<script>" not in contract.content
    receipt=c.get(base(org)+f"sales/{pk}/operations/{r.json()['id']}/receipt/?paper=a5")
    assert receipt.status_code==200 and b"size:A5 portrait" in receipt.content
    excel=c.get(base(org)+"report/?export=xlsx")
    assert excel.status_code==200
    with ZipFile(BytesIO(excel.content)) as z: assert b"<f>" not in z.read("xl/worksheets/sheet1.xml")
