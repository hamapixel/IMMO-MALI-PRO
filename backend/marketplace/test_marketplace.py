import uuid
from io import BytesIO
from PIL import Image
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient
from clients.test_clients import setup,session,User,PASSWORD,set_plan
from clients.services import usage
from platformops.models import Dossier,Plan
from organizations.models import Membership,Role,Permission
from properties.models import Property,Unit
from land.models import Parcel
from .models import Listing,ListingPhoto

pytestmark=pytest.mark.django_db
ROOT="/api/v1/marketplace/"

@pytest.fixture
def admin():
    return session(User.objects.create_superuser(username="admin16",password=PASSWORD))

@pytest.fixture(autouse=True)
def allow_upload(monkeypatch):
    monkeypatch.setattr("marketplace.views.rate_allowed",lambda *a,**kw:True)

def base(org): return ROOT+str(org.pk)+"/"
def ready(org,p):
    Dossier.objects.create(organization=org,status="approved")
    p.rent_xof=150000;p.sale_xof=5000000;p.save()
def payload(p,**kw):
    return {"request_key":str(uuid.uuid4()),"property_id":p.pk,"offer":"rent","title":"Villa à louer","description":"Maison lumineuse","phone":"+22370000000","whatsapp":True,"deposit_xof":150000,"confirmed":True,**kw}
def create(c,org,p,**kw):
    return c.post(base(org),payload(p,**kw),format="json")
def image_file(color="red"):
    im=Image.new("RGB",(200,100),color);buf=BytesIO()
    exif=Image.Exif();exif[270]="PRIVATE METADATA"
    im.save(buf,"JPEG",exif=exif)
    return SimpleUploadedFile("image.jpg",buf.getvalue(),content_type="image/jpeg")
def upload(c,org,pk,file=None,confirmed="true"):
    return c.post(base(org)+f"{pk}/photos/",{"file":file or image_file(),"confirmed":confirmed},format="multipart")
def decide(c,org,pk,action,**kw):
    return c.post(base(org)+f"{pk}/decision/",{"action":action,"confirmed":True,**kw},format="json")
def moderate(c,pk,action,**kw):
    return c.post(ROOT+f"moderation/{pk}/decision/",{"action":action,"confirmed":True,**kw},format="json")
def published(c,admin,org,p,**kw):
    r=create(c,org,p,**kw);assert r.status_code==201,r.json()
    o=r.json();pk=o["id"]
    r=upload(c,org,pk);assert r.status_code==201,r.json()
    r=decide(c,org,pk,"submit");assert r.status_code==200,r.json()
    r=moderate(admin,pk,"approve");assert r.status_code==200,r.json()
    return r.json()

def test_publication_requires_verified_dossier_photo_and_admin(setup,admin):
    user,org,other,outside,p=setup;c=session(user);anon=APIClient()
    p.rent_xof=150000;p.save()
    r=create(c,org,p);assert r.status_code==201,r.json();o=r.json();pk=o["id"]
    assert anon.get(ROOT+"public/").json()["count"]==0
    assert decide(c,org,pk,"submit").status_code==400
    assert upload(c,org,pk,confirmed="false").status_code==400
    r=upload(c,org,pk);assert r.status_code==201,r.json()
    photo=r.json()["photos"][0];ref=o["reference"]
    path=ROOT+f"public/{ref}/photos/{photo}/"
    assert anon.get(path).status_code==404
    assert session(other).get(base(org)+f"{pk}/photos/{photo}/").status_code==404
    assert decide(c,org,pk,"submit").status_code==400
    Dossier.objects.create(organization=org,status="approved")
    assert decide(c,org,pk,"submit").status_code==200
    assert moderate(c,pk,"approve").status_code==403
    assert anon.get(ROOT+f"public/{ref}/").status_code==404
    assert moderate(admin,pk,"approve").status_code==200
    assert anon.get(ROOT+"public/").json()["count"]==1
    d=anon.get(ROOT+f"public/{ref}/").json()
    assert d["price_xof"]==150000 and d["phone"]=="+22370000000"
    assert not {"id","property_id","branch","organization_id","reason","actor","latitude","longitude"}.intersection(d)
    photo_r=anon.get(path);assert photo_r.status_code==200 and photo_r["Content-Type"]=="image/jpeg"
    assert b"PRIVATE METADATA" not in photo_r.content
    assert not Image.open(BytesIO(photo_r.content)).getexif()
    assert decide(c,org,pk,"withdraw",reason="Retrait demandé").status_code==200
    assert anon.get(path).status_code==404

def test_availability_and_price_changes_withdraw_persistently(setup,admin):
    user,org,other,outside,p=setup;c=session(user);ready(org,p);anon=APIClient()
    o=published(c,admin,org,p);pk=o["id"];ref=o["reference"];photo=o["photos"][0]
    p.status="occupied";p.save(update_fields=["status"])
    assert Listing.objects.get(pk=pk).state=="withdrawn"
    assert anon.get(ROOT+"public/").json()["count"]==0
    assert anon.get(ROOT+f"public/{ref}/photos/{photo}/").status_code==404
    p.status="available";p.save(update_fields=["status"])
    assert anon.get(ROOT+f"public/{ref}/").status_code==404
    assert decide(c,org,pk,"submit").status_code==200
    assert moderate(admin,pk,"approve").status_code==200
    p.rent_xof=180000;p.save(update_fields=["rent_xof"])
    assert Listing.objects.get(pk=pk).state=="withdrawn"
    assert decide(c,org,pk,"submit").status_code==400
    r=c.patch(base(org)+f"{pk}/",payload(p),format="json");assert r.status_code==200,r.json()
    assert r.json()["price_xof"]==180000
    assert decide(c,org,pk,"submit").status_code==200
    assert moderate(admin,pk,"approve").status_code==200
    p.district="Nouveau quartier";p.save(update_fields=["district"])
    assert Listing.objects.get(pk=pk).state=="withdrawn"

def test_quota_duplicate_and_archive(setup,admin):
    user,org,other,outside,p=setup;c=session(user);ready(org,p);set_plan(org,max_listings=1)
    r=create(c,org,p);assert r.status_code==201,r.json();pk=r.json()["id"]
    assert create(c,org,p).status_code==400
    assert usage(org)["max_listings"]==1
    assert upload(c,org,pk).status_code==201
    assert decide(c,org,pk,"archive",reason="Archivage").status_code==200
    assert usage(org)["max_listings"]==0 and ListingPhoto.objects.count()==0
    assert create(c,org,p).status_code==201
    assert Listing.objects.count()==2

def test_parcels_units_and_public_filters(setup,admin):
    user,org,other,outside,p=setup;c=session(user);ready(org,p)
    parent=Property.objects.create(organization=org,branch=p.branch,name="Immeuble",kind="building",city="Bamako",region="Bamako",container=True,status="occupied")
    unit=Unit.objects.create(property=parent,name="Appartement",kind="apartment",rent_xof=80000)
    land=Parcel.objects.create(organization=org,branch=p.branch,code="A1",name="Terrain",area_m2=300,price_xof=3000000,region="Bamako",city="Bamako")
    x=published(c,admin,org,p,property_id=parent.pk,unit_id=unit.pk,title="Appartement à louer",deposit_xof=0)
    y=published(c,admin,org,p,property_id=None,parcel_id=land.pk,offer="sale",title="Terrain à vendre",deposit_xof=0)
    a=APIClient()
    assert a.get(ROOT+"public/?kind=parcel").json()["count"]==1
    assert a.get(ROOT+"public/?q=Appartement&max_price=100000").json()["items"][0]["reference"]==x["reference"]
    assert a.get(ROOT+"public/?references="+y["reference"]).json()["items"][0]["reference"]==y["reference"]
    assert a.get(ROOT+"public/?references=").json()["count"]==0
    assert a.get(ROOT+"public/?references=bad").status_code==400
    land.status="reserved";land.save(update_fields=["status"])
    assert a.get(ROOT+"public/?kind=parcel").json()["count"]==0
    unit.status="sale_locked";unit.save(update_fields=["status"])
    assert a.get(ROOT+"public/").json()["count"]==0

def test_agent_scope_and_private_upload_validation(setup,admin):
    user,org,other,outside,p=setup;c=session(user);ready(org,p)
    e=User.objects.create_user(username="agent16",password=PASSWORD)
    m=Membership.objects.create(organization=org,user=e);r=Role.objects.create(organization=org,name="Agent")
    r.permissions.add(*Permission.objects.filter(code__in=["property.view","listing.publish","listing.unpublish"]))
    m.roles.add(r);ec=session(e)
    assert create(ec,org,p).status_code==404
    p.branch.members.add(m);p.members.add(m)
    x=create(ec,org,p);assert x.status_code==201,x.json();pk=x.json()["id"]
    assert ec.get(base(org)).json()["count"]==1
    assert upload(ec,org,pk,SimpleUploadedFile("fake.jpg",b"not image",content_type="image/jpeg")).status_code==400
    assert upload(ec,org,pk).status_code==201
    assert upload(ec,org,pk).status_code==400
    p.members.remove(m)
    assert ec.get(base(org)+f"{pk}/").status_code==404
    assert ec.get(ROOT+"moderation/").status_code==403

def test_module_dossier_and_mfa_revoke_public_access(setup,admin):
    user,org,other,outside,p=setup;c=session(user);ready(org,p);set_plan(org)
    x=published(c,admin,org,p)
    assert session(user,False).get(base(org)).status_code==403
    d=Dossier.objects.get(organization=org);d.status="rejected";d.save()
    assert Listing.objects.get(pk=x["id"]).state=="withdrawn"
    d.status="approved";d.save()
    assert decide(c,org,x["id"],"submit").status_code==200
    assert moderate(admin,x["id"],"approve").status_code==200
    plan=org.platform_subscription.plan;plan.modules=["property"];plan.save()
    assert APIClient().get(ROOT+"public/").json()["count"]==0
    assert Listing.objects.get(pk=x["id"]).state=="withdrawn"
    assert c.get(base(org)).status_code==403

def test_publication_checks_explain_blockers_and_refresh(setup,admin):
    user,org,other,outside,p=setup;c=session(user);p.rent_xof=150000;p.save()
    r=create(c,org,p);assert r.status_code==201,r.json()
    pk=r.json()["id"];path=base(org)+f"{pk}/"
    checks={x["code"]:x for x in r.json()["publication_checks"]}
    assert not checks["dossier"]["ok"] and not checks["photos"]["ok"]
    assert checks["asset"]["ok"] and checks["price"]["ok"]
    assert not r.json()["eligible"]
    blocked=decide(c,org,pk,"submit")
    assert blocked.status_code==400 and "dossier administratif" in str(blocked.json())
    Dossier.objects.create(organization=org,status="approved")
    assert upload(c,org,pk).status_code==201
    fresh=c.get(path).json()
    assert fresh["eligible"] and all(x["ok"] for x in fresh["publication_checks"])
    assert decide(c,org,pk,"submit").status_code==200
    assert c.get(ROOT+f"moderation/{pk}/").status_code==403
    assert admin.get(ROOT+f"moderation/{pk}/").json()["eligible"]
    assert moderate(admin,pk,"approve").status_code==200
    assert "publication_checks" not in APIClient().get(ROOT+f"public/{fresh['reference']}/").json()
    p.rent_xof=200000;p.save(update_fields=["rent_xof"])
    fresh=c.get(path).json()
    assert not {x["code"]:x["ok"] for x in fresh["publication_checks"]}["price"]
    assert fresh["state"]=="withdrawn"
