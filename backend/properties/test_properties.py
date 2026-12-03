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
from .models import Property, Unit, Branch
from .services import usage

pytestmark = pytest.mark.django_db
User=get_user_model()
PASSWORD="Secure-demo-password-926!"
def client(user, verified=True):
    c=APIClient()
    c.force_login(user)
    s=c.session
    s["mfa_verified"]=verified
    s.save()
    return c

@pytest.fixture
def setup():
    founder=User.objects.create_user(username="agency",account_type="agency",password=PASSWORD)
    other=User.objects.create_user(username="other",account_type="owner",password=PASSWORD)
    org=provision_organization(founder)
    other_org=provision_organization(other)
    return founder,org,other,other_org

def base(org):
    return f"/api/v1/properties/{org.pk}/"

def payload(org,**extra):
    return {"name":"Concession test","kind":"compound","container":True,"region":"Bamako","city":"Bamako","district":"Faladié","branch_id":org.branches.get(is_main=True).pk,"rent_xof":0,**extra}

def create(c,org,**extra):
    r=c.post(base(org),payload(org,**extra),format="json")
    assert r.status_code==201, r.json()
    return r.json()

def plan(org,**kwargs):
    p=Plan.objects.create(name="Test",monthly_xof=1000,**kwargs)
    today=timezone.localdate()
    Subscription.objects.create(organization=org,plan=p,starts_on=today,ends_on=today+timedelta(days=30))
    return p

def test_main_branch_and_quota(setup):
    founder,org,other,other_org=setup
    c=client(founder)
    assert org.branches.count()==1
    plan(org,max_agencies=2,max_properties=2)
    assert c.post(base(org)+"branches/",{"name":"Sikasso"},format="json").status_code==201
    assert c.post(base(org)+"branches/",{"name":"Ségou"},format="json").status_code==400
    p=create(c,org)
    url=base(org)+f"{p['id']}/units/"
    assert c.post(url,{"name":"Porte 01","kind":"room","rent_xof":50000},format="json").status_code==201
    assert c.post(url,{"name":"Porte 02","kind":"room"},format="json").status_code==400
    assert c.post(base(org),payload(org),format="json").status_code==400
    assert usage(org)=={"max_agencies":2,"max_properties":2}
    assert client(other).get(base(org)).status_code==404
    assert c.post(base(org),payload(org,branch_id=other_org.branches.get().pk),format="json").status_code==400

def test_cross_organization_and_unit_validation(setup):
    founder,org,other,other_org=setup
    c=client(founder)
    p=create(c,org)
    own=create(client(other),other_org)
    assert c.get(base(org)+f"{own['id']}/").status_code==404
    assert c.post(base(org),payload(org,branch_id=other_org.branches.get().pk),format="json").status_code==404
    assert c.post(base(org),payload(org,latitude="90.1",longitude="1"),format="json").status_code==400
    assert c.post(base(org),payload(org,latitude="12.5"),format="json").status_code==400
    assert c.post(base(org),payload(org,rent_xof=-1),format="json").status_code==400
    path=base(org)+f"{p['id']}/"
    u=c.post(path+"units/",{"name":"Porte 01","kind":"room"},format="json").json()
    assert c.patch(path+"units/"+str(u["id"])+"/",{"rent_xof":60000},format="json").status_code==200
    assert c.patch(path,{"container":False},format="json").status_code==400
    assert c.get(path+"units/").json()["count"]==1
    individual=create(c,org,name="Villa",container=False,kind="villa")
    assert c.post(base(org)+f"{individual['id']}/units/",{"name":"Autre","kind":"room"},format="json").status_code==400
    assert p["reference"]!=individual["reference"]
    assert AuditLog.objects.filter(organization=org,action="unit.updated").exists()

def test_employee_scope_requires_role_and_assignment(setup):
    founder,org,other,other_org=setup
    c=client(founder)
    p=create(c,org)
    second=create(c,org,name="Autre")
    employee=User.objects.create_user(username="employee",password=PASSWORD)
    member=Membership.objects.create(organization=org,user=employee)
    member.roles.add(org.roles.get(name="Agent immobilier"))
    a=client(employee)
    assert a.get(base(org)).json()["count"]==0
    assert a.get(base(org)+f"{p['id']}/").status_code==404
    assert c.patch(base(org)+f"{p['id']}/assign/",{"member_ids":[member.pk]},format="json").status_code==200
    assert a.get(base(org)).json()["count"]==1
    assert a.get(base(org)+f"{second['id']}/").status_code==404
    assert a.patch(base(org)+f"{p['id']}/",{"name":"Interdit"},format="json").status_code==403
    assert a.patch(base(org)+f"{p['id']}/assign/",{"member_ids":[]},format="json").status_code==403
    assert c.patch(base(org)+f"{p['id']}/assign/",{"member_ids":[other_org.memberships.get().pk]},format="json").status_code==400
    assert c.patch(base(org)+f"{p['id']}/assign/",{"member_ids":[]},format="json").status_code==200
    assert a.get(base(org)).json()["count"]==0

def test_module_and_mfa_enforced(setup):
    founder,org,_,_=setup
    assert client(founder,False).get(base(org)).status_code==403
    plan(org,modules=["rental"])
    c=client(founder)
    assert c.get(base(org)).status_code==403
    assert c.post(base(org),payload(org),format="json").status_code==403
    assert c.get(base(org)+"branches/").status_code==200

def test_photo_private_and_audited(setup):
    founder,org,other,_=setup
    c=client(founder)
    p=create(c,org)
    path=base(org)+f"{p['id']}/photos/"
    # Minimal JPEG signature fixture: decoder/antivirus hardening remains before production.
    with patch("properties.views.rate_allowed",return_value=True):
        assert c.post(path,{"file":SimpleUploadedFile("bad.svg",b"<svg>unsafe</svg>")},format="multipart").status_code==400
        r=c.post(path,{"file":SimpleUploadedFile("test.jpg",b"\xff\xd8\xff"+b"x"*12+b"\xff\xd9",content_type="image/jpeg")},format="multipart")
    assert r.status_code==201
    url=path+str(r.json()["id"])+"/"
    assert client(other).get(url).status_code==404
    photo=c.get(url)
    assert photo.status_code==200
    assert photo["Content-Type"]=="image/jpeg"
    assert "no-store" in photo["Cache-Control"]
    assert c.delete(url).status_code==204
    assert c.get(url).status_code==404
    assert AuditLog.objects.filter(organization=org,action="property.photo_removed").exists()


def test_residential_layout_per_door_and_legacy_compatibility(setup):
    founder,org,other,_=setup
    c=client(founder)
    plan(org,max_properties=20)
    p=create(c,org,name="Résidence Diarra")
    url=base(org)+f"{p['id']}/units/"
    configurations=[(1,0,"outside",15000),(1,0,"inside",25000),(1,1,"outside",35000),(1,1,"inside",45000),(2,1,"inside",75000)]
    ids=[]
    for index,(bedrooms,living_rooms,location,rent) in enumerate(configurations,1):
        data={"name":f"Porte {index:02}","kind":"room","bedrooms":bedrooms,"living_rooms":living_rooms,"bathroom_location":location,"bathroom_access":"private","rent_xof":rent}
        response=c.post(url,data,format="json")
        assert response.status_code==201,response.json()
        result=response.json()
        assert all(result[k]==v for k,v in data.items())
        ids.append(result["id"])
    units=c.get(url).json()["items"]
    assert len(units)==5
    assert sum(u["rent_xof"] for u in units)==195000
    assert c.patch(url+str(ids[0])+"/",{"bedrooms":-1},format="json").status_code==400
    assert c.patch(url+str(ids[0])+"/",{"bathroom_location":"invalid"},format="json").status_code==400
    assert client(other).patch(url+str(ids[0])+"/",{"bedrooms":3},format="json").status_code==404
    legacy=c.post(url,{"name":"Ancienne porte","kind":"room"},format="json")
    assert legacy.status_code==201
    assert legacy.json()["bedrooms"] is None
    assert legacy.json()["bathroom_location"]==""
    individual=create(c,org,name="Villa",container=False,kind="villa",bedrooms=3,living_rooms=1,bathroom_location="inside")
    assert individual["bedrooms"]==3
    assert c.get(base(org)+str(individual["id"])+"/").json()["bathroom_location"]=="inside"
