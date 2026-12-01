import uuid
from datetime import timedelta
from io import BytesIO
from zipfile import ZipFile
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from clients.test_clients import User,PASSWORD,session,person,set_plan
from clients.models import Client
from clients.services import usage
from organizations.models import Membership,Role
from organizations.services import provision_organization
from properties.models import Branch
from cashbook.models import Entry
from .models import Parcel,Reservation

pytestmark=pytest.mark.django_db

@pytest.fixture
def land_setup():
    user=User.objects.create_user(username="land12",account_type="agency",password=PASSWORD)
    org=provision_organization(user);b=org.branches.get()
    seller=Client.objects.create(organization=org,is_seller=True,first_name="Vendeur",last_name="Test")
    buyer=Client.objects.create(organization=org,is_buyer=True,first_name="Acheteur",last_name="Test")
    return user,org,b,seller,buyer

def base(org): return f"/api/v1/land/{org.pk}/"
def parcel(c,org,b,seller,**extra):
    return c.post(base(org)+"parcels/",{"branch_id":b.pk,"seller_id":seller.pk if seller else None,"authorization_reference":"Autorisation test","code":"P-001","name":"Parcelle test","region":"Bamako","city":"Bamako","area_m2":300,"price_xof":2500000,**extra},format="json")
def reserve(c,org,pk,buyer,**extra):
    return c.post(base(org)+f"parcels/{pk}/reserve/",{"buyer_id":buyer.pk,"request_key":str(uuid.uuid4()),"expires_on":str(timezone.localdate()+timedelta(days=5)),**extra},format="json")
def release(c,org,pk,action="release",reason="Annulation demandée"):
    return c.post(base(org)+f"reservations/{pk}/release/",{"action":action,"reason":reason},format="json")

def test_sales_directory_roles_are_explicit(land_setup):
    user,org,b,seller,buyer=land_setup;c=session(user)
    p=f"/api/v1/clients/{org.pk}/"
    assert c.get(p+"landlord/").json()["count"]==0
    assert c.get(p+"tenant/").json()["count"]==0
    assert c.get(p+"buyer/").json()["count"]==1
    assert c.get(p+"seller/").json()["count"]==1
    a=person(c,org,"buyer")
    assert a["is_buyer"] and not a["is_seller"] and not a["is_landlord"] and not a["is_tenant"]
    path=p+f"buyer/{a['id']}/role/"
    assert c.post(path,{"role":"seller"},format="json").status_code==400
    r=c.post(path,{"role":"seller","confirmed":True},format="json")
    assert r.status_code==200 and r.json()["reference"]==a["reference"]
    assert c.post(path,{"role":"seller","action":"remove","reason":"Erreur"},format="json").status_code==200
    assert c.get(p+"seller/").json()["count"]==1
    assert usage(org)["max_clients"]==3

def test_development_series_quota_and_distinct_parcel_codes(land_setup):
    user,org,b,seller,buyer=land_setup;c=session(user)
    set_plan(org,max_parcels=1,max_lots=1)
    d=c.post(base(org)+"developments/",{"branch_id":b.pk,"name":"Jardins","region":"Bamako","city":"Bamako"},format="json")
    assert d.status_code==201,d.json()
    s=c.post(base(org)+f"developments/{d.json()['id']}/series/",{"code":"a"},format="json")
    assert s.status_code==201 and s.json()["code"]=="A"
    assert c.post(base(org)+f"developments/{d.json()['id']}/series/",{"code":"A"},format="json").status_code==400
    assert parcel(c,org,b,seller).status_code==201
    assert parcel(c,org,b,seller,code="P-002").status_code==400
    assert parcel(c,org,b,seller,code="L-001",series_id=s.json()["id"]).status_code==201
    assert parcel(c,org,b,seller,code="L-002",series_id=s.json()["id"]).status_code==400
    assert usage(org)["max_parcels"]==1 and usage(org)["max_lots"]==1
    assert c.get(base(org)+"parcels/?kind=lot").json()["count"]==1
    assert c.get(base(org)+"overview/").json()["area_m2"]==600

def test_reservation_is_atomic_idempotent_and_nonfinancial(land_setup):
    user,org,b,seller,buyer=land_setup;c=session(user)
    p=parcel(c,org,b,seller);assert p.status_code==201,p.json()
    pid=p.json()["id"];key=str(uuid.uuid4())
    r=reserve(c,org,pid,buyer,request_key=key);assert r.status_code==201,r.json()
    assert reserve(c,org,pid,buyer,request_key=key).status_code==200
    assert reserve(c,org,pid,buyer).status_code==400
    assert reserve(c,org,pid,buyer,request_key=key,note="Autre").status_code==400
    assert Parcel.objects.get(pk=pid).status=="reserved"
    assert Reservation.objects.count()==1 and Entry.objects.count()==0
    assert c.patch(base(org)+f"parcels/{pid}/",{"price_xof":1000000},format="json").status_code==400
    assert c.post(base(org)+f"parcels/{pid}/status/",{"status":"available","reason":"Test"},format="json").status_code==400
    assert c.post(f"/api/v1/clients/{org.pk}/buyer/{buyer.pk}/role/",{"role":"tenant","confirmed":True},format="json").status_code==200
    assert c.post(f"/api/v1/clients/{org.pk}/buyer/{buyer.pk}/role/",{"role":"buyer","action":"remove","reason":"Test"},format="json").status_code==400
    assert release(c,org,r.json()["id"],"expire").status_code==400
    assert release(c,org,r.json()["id"],reason="").status_code==400
    assert release(c,org,r.json()["id"]).status_code==200
    assert Parcel.objects.get(pk=pid).status=="available"
    assert release(c,org,r.json()["id"]).status_code==400
    assert c.patch(base(org)+f"parcels/{pid}/",{"name":"Parcelle renommée","price_xof":3000000},format="json").status_code==200
    history=c.get(base(org)+"reservations/").json()["items"][0]
    assert history["parcel"]=="Parcelle test" and history["price_xof"]==2500000
    assert reserve(c,org,pid,buyer).status_code==201

def test_expired_reservation_requires_explicit_release(land_setup):
    user,org,b,seller,buyer=land_setup;c=session(user)
    p=parcel(c,org,b,seller).json();r=reserve(c,org,p["id"],buyer).json()
    Reservation.objects.filter(pk=r["id"]).update(expires_on=timezone.localdate()-timedelta(days=1))
    assert c.get(base(org)+"overview/").json()["expired"]==1
    assert c.get(base(org)+"reservations/?state=overdue").json()["count"]==1
    assert reserve(c,org,p["id"],buyer).status_code==400
    assert release(c,org,r["id"],"expire").status_code==200
    assert Parcel.objects.get(pk=p["id"]).status=="available"

def test_scope_mfa_and_permissions(land_setup):
    user,org,b,seller,buyer=land_setup;c=session(user)
    p=parcel(c,org,b,seller).json()
    other=User.objects.create_user(username="outside12",account_type="agency",password=PASSWORD);outside=provision_organization(other)
    alien=Client.objects.create(organization=outside,is_buyer=True,first_name="Externe")
    assert session(other).get(base(org)+"parcels/").status_code==404
    assert session(user,False).get(base(org)+"overview/").status_code==403
    assert reserve(c,org,p["id"],alien).status_code==404
    emp=User.objects.create_user(username="landagent12",password=PASSWORD);member=Membership.objects.create(organization=org,user=emp)
    # Custom role uses the same permission catalog as the UI.
    role=Role.objects.create(organization=org,name="Lecture foncier")
    from organizations.models import Permission
    role.permissions.add(Permission.objects.get(code="land.view"))
    member.roles.add(role)
    ec=session(emp)
    assert ec.get(base(org)+"parcels/").json()["count"]==0
    b.members.add(member)
    assert ec.get(base(org)+"parcels/").json()["count"]==1
    assert reserve(ec,org,p["id"],buyer).status_code==403
    assert ec.get(base(org)+f"parcels/{p['id']}/documents/").status_code==403

def test_status_coordinates_and_agency_authorization(land_setup):
    user,org,b,seller,buyer=land_setup;c=session(user)
    assert parcel(c,org,b,None).status_code==400
    assert parcel(c,org,b,seller,authorization_reference="").status_code==400
    assert parcel(c,org,b,seller,latitude="12.123456").status_code==400
    assert parcel(c,org,b,seller,latitude="100",longitude="0").status_code==400
    p=parcel(c,org,b,seller,latitude="12.123456",longitude="-8.123456");assert p.status_code==201,p.json()
    assert parcel(c,org,b,seller,code="p-001").status_code==400
    pid=p.json()["id"]
    path=base(org)+f"parcels/{pid}/status/"
    assert c.post(path,{"status":"sold","reason":"Test"},format="json").status_code==400
    assert c.post(path,{"status":"disputed","reason":"Dossier en contrôle"},format="json").status_code==200
    assert reserve(c,org,pid,buyer).status_code==400
    assert c.post(path,{"status":"available","reason":"Contrôle terminé"},format="json").status_code==200
    assert reserve(c,org,pid,buyer).status_code==201

def test_private_documents_and_safe_exports(land_setup):
    user,org,b,seller,buyer=land_setup;c=session(user)
    set_plan(org,max_documents=1)
    p=parcel(c,org,b,seller,name="=SUM(1,2) <script>test</script>").json();pid=p["id"]
    path=base(org)+f"parcels/{pid}/documents/"
    def upload(content): return c.post(path,{"label":"Dossier","file":SimpleUploadedFile("piece.pdf",content,content_type="application/pdf")},format="multipart")
    assert upload(b"invalid").status_code==400
    d=upload(b"%PDF-1.4\nTest");assert d.status_code==201,d.json()
    assert upload(b"%PDF-1.4\nAutre").status_code==400
    assert usage(org)["max_documents"]==1
    response=c.get(path+str(d.json()["id"])+"/")
    assert response.status_code==200 and response["Content-Disposition"].startswith("attachment")
    report=c.get(base(org)+"report/?paper=landscape")
    assert report.status_code==200 and b"&lt;script&gt;" in report.content and b"<script>" not in report.content
    excel=c.get(base(org)+"report/?export=xlsx")
    assert excel.status_code==200
    with ZipFile(BytesIO(excel.content)) as z:
        sheet=z.read("xl/worksheets/sheet1.xml")
        assert b't="inlineStr"' in sheet and b"=SUM(1,2)" in sheet and b"<f>" not in sheet
    r=reserve(c,org,pid,buyer).json()
    receipt=c.get(base(org)+f"reservations/{r['id']}/receipt/")
    assert receipt.status_code==200 and "non financière" in receipt.content.decode()
    assert Entry.objects.count()==0

def test_independent_owner_does_not_require_seller(land_setup):
    user=User.objects.create_user(username="landowner12",account_type="owner",password=PASSWORD)
    org=provision_organization(user);b=org.branches.get();c=session(user)
    p=parcel(c,org,b,None,authorization_reference="");assert p.status_code==201,p.json()
    assert p.json()["seller_id"] is None
