from datetime import timedelta
from unittest.mock import patch
import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient
from organizations.services import provision_organization
from organizations.models import Membership
from clients.models import Client, Ownership, Mandate
from clients.services import usage
from properties.models import Property, Unit
from platformops.models import Plan, Subscription
from .models import Lease, ContractTemplate

pytestmark=pytest.mark.django_db
User=get_user_model()
PASSWORD="Secure-demo-password-926!"
def session(user,verified=True):
    c=APIClient();c.force_login(user)
    s=c.session;s["mfa_verified"]=verified;s.save()
    return c

@pytest.fixture
def setup():
    user=User.objects.create_user(username="agency08",account_type="agency",password=PASSWORD)
    other=User.objects.create_user(username="other08",account_type="owner",password=PASSWORD)
    org=provision_organization(user);outside=provision_organization(other)
    p=Property.objects.create(organization=org,branch=org.branches.get(is_main=True),name="Boutique",kind="shop",region="Bamako",city="Bamako",rent_xof=35000)
    tenant=Client.objects.create(organization=org,is_tenant=True,first_name="A",last_name="Test")
    landlord=Client.objects.create(organization=org,is_landlord=True,first_name="B",last_name="Test")
    own=Ownership.objects.create(client=landlord,property=p)
    m=Mandate.objects.create(organization=org,ownership=own,starts_on=timezone.localdate(),commission_kind="percent",commission_value=5,status="active")
    return user,org,other,outside,p,tenant,m

def base(org):
    return f"/api/v1/leases/{org.pk}/"

def body(p,t,**extra):
    return {"tenant_id":t.pk,"property_id":p.pk,"starts_on":str(timezone.localdate()),"rent_xof":35000,"deposit_xof":35000,"advance_xof":0,"due_day":5,**extra}

def create(c,org,p,t,**extra):
    r=c.post(base(org),body(p,t,**extra),format="json")
    assert r.status_code==201,r.json()
    return r.json()

def test_lifecycle_and_occupancy(setup):
    user,org,other,_,p,t,_=setup;c=session(user)
    a=create(c,org,p,t);b=create(c,org,p,t)
    path=base(org)+str(a["id"])+"/"
    assert c.post(path+"transition/",{"action":"activate"},format="json").status_code==200
    p.refresh_from_db();assert p.status=="occupied"
    assert c.post(base(org)+str(b["id"])+"/transition/",{"action":"activate"},format="json").status_code==400
    assert c.patch(path,{"rent_xof":100},format="json").status_code==400
    assert c.patch(f"/api/v1/properties/{org.pk}/{p.pk}/",{"status":"available"},format="json").status_code==400
    assert c.patch(f"/api/v1/clients/{org.pk}/tenant/{t.pk}/",{"active":False},format="json").status_code==400
    assert session(other).get(path).status_code==404
    assert session(user,False).get(path).status_code==403
    assert c.post(path+"transition/",{"action":"end","reason":""},format="json").status_code==400
    assert c.post(path+"transition/",{"action":"end","reason":"Fin convenue"},format="json").status_code==200
    p.refresh_from_db();assert p.status=="available"

def test_mandate_required_and_unit_scope(setup):
    user,org,_,_,p,t,m=setup;c=session(user)
    p.container=True;p.save()
    a=Unit.objects.create(property=p,name="Porte 1",kind="room")
    b=Unit.objects.create(property=p,name="Porte 2",kind="room")
    assert c.post(base(org),body(p,t),format="json").status_code==400
    one=create(c,org,p,t,unit_id=a.pk);two=create(c,org,p,t,unit_id=b.pk)
    url=lambda x:base(org)+str(x["id"])+"/transition/"
    m.status="ended";m.save()
    assert c.post(url(one),{"action":"activate"},format="json").status_code==400
    m.status="active";m.save()
    assert c.post(url(one),{"action":"activate"},format="json").status_code==200
    assert c.post(url(two),{"action":"activate"},format="json").status_code==200
    a.refresh_from_db();b.refresh_from_db();p.refresh_from_db()
    assert (a.status,b.status,p.status)==("occupied","occupied","available")
    assert c.patch(f"/api/v1/properties/{org.pk}/{p.pk}/units/{a.pk}/",{"status":"available"},format="json").status_code==400

def test_quota_and_renewal(setup):
    user,org,_,_,p,t,_=setup;c=session(user)
    today=timezone.localdate()
    plan=Plan.objects.create(name="Lease test",monthly_xof=5000,max_contracts=3,max_leases=2,max_templates=1)
    Subscription.objects.create(organization=org,plan=plan,starts_on=today,ends_on=today+timedelta(days=30))
    template=c.post(base(org)+"templates/",{"name":"Modèle"},format="json")
    assert template.status_code==201
    assert c.post(base(org)+"templates/",{"name":"Autre"},format="json").status_code==400
    a=create(c,org,p,t,ends_on=str(today),template_id=template.json()["id"])
    path=base(org)+str(a["id"])+"/"
    assert c.post(path+"transition/",{"action":"activate"},format="json").status_code==200
    new=c.post(path+"renew/",body(p,t,starts_on=str(today+timedelta(days=1))),format="json")
    assert new.status_code==201 and new.json()["previous_id"]==a["id"]
    assert c.post(path+"renew/",body(p,t,starts_on=str(today+timedelta(days=1))),format="json").status_code==400
    assert c.post(base(org),body(p,t),format="json").status_code==400
    assert usage(org)["max_contracts"]==3 and usage(org)["max_leases"]==2 and usage(org)["max_templates"]==1

def test_print_snapshot_and_escaping(setup):
    user,org,other,_,p,t,_=setup;c=session(user)
    template=c.post(base(org)+"templates/",{"name":"Standard","header":"Adresse test","clauses":"<script>alert(1)</script>"},format="json").json()
    a=create(c,org,p,t,template_id=template["id"])
    path=base(org)+str(a["id"])+"/"
    assert c.post(path+"transition/",{"action":"activate"},format="json").status_code==200
    assert c.patch(base(org)+"templates/"+str(template["id"])+"/",{"clauses":"Nouvelle clause"},format="json").status_code==200
    out=c.get(path+"print/")
    assert out.status_code==200
    assert b"&lt;script&gt;" in out.content and b"Nouvelle clause" not in out.content
    assert b"35 000 FCFA" in out.content and b"size:A4" in out.content
    assert "no-store" in out["Cache-Control"]
    assert session(other).get(path+"print/").status_code==404

def test_owner_and_cross_tenant_selection(setup):
    _,org,other,outside,p,t,_=setup;c=session(other)
    home=Property.objects.create(organization=outside,branch=outside.branches.get(),name="Maison",kind="house",region="Bamako",city="Bamako")
    own=Client.objects.create(organization=outside,is_tenant=True,first_name="C",last_name="Test")
    assert c.post(base(outside),body(p,own),format="json").status_code==404
    assert c.post(base(outside),body(home,t),format="json").status_code==404
    a=create(c,outside,home,own)
    assert c.post(base(outside)+str(a["id"])+"/transition/",{"action":"activate"},format="json").status_code==200

def test_formatted_clauses_and_atomic_logo_copy(setup):
    user,org,other,outside,p,tenant,_=setup;c=session(user)
    import json
    # Signature-only fixture; full image decoding remains a production hardening task.
    raw=b"\xff\xd8\xff"+b"test-image"+b"\xff\xd9"
    clauses="#!immo-clauses-v1\n# Article 1\n**Loyer** __échéance__ <script>alert(1)</script>\n1. Exemple"
    path=base(org)+"templates/"
    with patch("leases.views.rate_allowed",return_value=True):
        r=c.post(path,{"payload":json.dumps({"name":"Avec logo","clauses":clauses}),"file":SimpleUploadedFile("logo.jpg",raw,content_type="image/jpeg")},format="multipart")
        assert r.status_code==201,r.json()
        bad=c.post(path,{"payload":json.dumps({"name":"Invalide"}),"file":SimpleUploadedFile("logo.svg",b"<svg>unsafe</svg>")},format="multipart")
        assert bad.status_code==400
        assert not org.contract_templates.filter(name="Invalide").exists()
    source=r.json()["id"]
    assert c.get(path+str(source)+"/").json()["logo"].startswith("data:image/jpeg;base64,")
    assert session(other).get(path+str(source)+"/").status_code==404
    copy=c.post(path,{"name":"Copie","clauses":clauses,"copy_logo_from":source},format="json")
    assert copy.status_code==201 and copy.json()["has_logo"]
    assert session(other).post(base(outside)+"templates/",{"name":"Interdit","copy_logo_from":source},format="json").status_code==404
    a=create(c,org,p,tenant,template_id=copy.json()["id"])
    url=base(org)+str(a["id"])+"/"
    assert c.post(url+"transition/",{"action":"activate"},format="json").status_code==200
    out=c.get(url+"print/").content.decode()
    assert "<h3>Article 1</h3>" in out and "<strong>Loyer</strong>" in out and "<u>échéance</u>" in out
    assert "&lt;script&gt;" in out and "<script>" not in out
    assert "data:image/jpeg;base64," in out
    assert c.patch(path+str(source)+"/",{"remove_logo":True},format="json").status_code==200
    assert not org.contract_templates.get(pk=source).logo
    assert org.contract_templates.get(pk=copy.json()["id"]).logo

def test_legacy_article_headings_print_without_changing_snapshot(setup):
    user,org,_,_,p,tenant,_=setup
    c=session(user)
    clauses="**Article 1 — Objet de la location**\nTexte original <script>alert(1)</script>.\n\n**Article 8 — Litiges\nAutre texte avec **marques**."
    template=ContractTemplate.objects.create(organization=org,name="Ancien modèle",clauses=clauses)
    a=create(c,org,p,tenant,template_id=template.pk)
    path=base(org)+str(a["id"])+"/"
    assert c.post(path+"transition/",{"action":"activate"},format="json").status_code==200
    out=c.get(path+"print/").content.decode()
    assert "<h3>Article 1 — Objet de la location</h3>" in out
    assert "<h3>Article 8 — Litiges</h3>" in out
    assert "Autre texte avec **marques**." in out
    assert "&lt;script&gt;" in out and "<script>" not in out
    assert Lease.objects.get(pk=a["id"]).snapshot["clauses"]==clauses
    template.refresh_from_db()
    assert template.clauses==clauses
