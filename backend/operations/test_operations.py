import uuid
from datetime import timedelta
from io import BytesIO
from zipfile import ZipFile
import pytest
from django.utils import timezone
from clients.test_clients import setup,session,User,PASSWORD,set_plan
from organizations.models import Membership,Role,Permission
from clients.models import Client
from cashbook.models import Entry,ManualOperation
from cashbook.test_cashbook import manual,decide
from properties.models import Branch
from .models import WorkItem,ExpenseLink

pytestmark=pytest.mark.django_db
def base(org): return f"/api/v1/operations/{org.pk}/"
def create(c,org,kind,b,**extra):
    return c.post(base(org)+kind+"/",{"request_key":str(uuid.uuid4()),"branch_id":b.pk,"title":"Dossier test",**extra},format="json")
def move(c,org,kind,pk,state,result="Contrôle effectué"):
    return c.post(base(org)+f"{kind}/{pk}/transition/",{"state":state,"result":result},format="json")
def prospect(c,org,b,**extra):
    return create(c,org,"prospect",b,contact_first_name="Moussa",contact_last_name="Traore",phone="+22370000000",interest="rent",**extra)
def agent(org,b,p,code="task.manage"):
    e=User.objects.create_user(username="agent14",password=PASSWORD)
    m=Membership.objects.create(organization=org,user=e)
    r=Role.objects.create(organization=org,name="Activités test")
    r.permissions.add(Permission.objects.get(code=code),Permission.objects.get(code="property.view"))
    m.roles.add(r);b.members.add(m);p.members.add(m)
    return e,m,r

def test_task_assignment_and_scope(setup):
    user,org,other,outside,p=setup;b=p.branch;c=session(user)
    e,m,r=agent(org,b,p)
    t=create(c,org,"task",b,property_id=p.pk,assignee_id=m.pk);assert t.status_code==201,t.json()
    pk=t.json()["id"];ec=session(e)
    assert ec.get(base(org)+"task/").json()["count"]==1
    assert session(other).get(base(org)+"task/").status_code==404
    assert session(user,False).get(base(org)+"task/").status_code==403
    assert ec.get(base(org)+"maintenance/").status_code==403
    assert move(ec,org,"task",pk,"done").status_code==200
    assert move(ec,org,"task",pk,"open").status_code==400
    p.members.remove(m)
    assert ec.get(base(org)+f"task/{pk}/").status_code==404

def test_prospect_conversion_explicit_and_preserves_identity(setup):
    user,org,other,outside,p=setup;c=session(user);b=p.branch
    t=prospect(c,org,b);assert t.status_code==201,t.json()
    pk=t.json()["id"];path=base(org)+f"prospect/{pk}/convert/"
    assert c.post(path,{"role":"tenant","confirmed":True},format="json").status_code==400
    assert move(c,org,"prospect",pk,"qualified").status_code==200
    assert c.post(path,{"role":"buyer","confirmed":True},format="json").status_code==400
    assert c.post(path,{"role":"tenant","confirmed":False},format="json").status_code==400
    existing=Client.objects.create(organization=org,first_name="Moussa",last_name="Traore",phone="+22370000000",is_tenant=True)
    assert c.post(path,{"role":"tenant","confirmed":True},format="json").status_code==400
    r=c.post(path,{"role":"tenant","client_id":existing.pk,"confirmed":True},format="json")
    assert r.status_code==200,r.json()
    assert r.json()["client_reference"]==str(existing.reference)
    assert Client.objects.count()==1 and not existing.is_buyer and not existing.is_landlord
    assert c.post(path,{"role":"tenant","client_id":existing.pk,"confirmed":True},format="json").status_code==400

def test_new_buyer_and_client_quota(setup):
    user,org,other,outside,p=setup;c=session(user);b=p.branch
    r=create(c,org,"prospect",b,contact_first_name="Awa",contact_last_name="Test",email="awa@example.test",interest="buy")
    pk=r.json()["id"];assert move(c,org,"prospect",pk,"qualified").status_code==200
    d=c.post(base(org)+f"prospect/{pk}/convert/",{"role":"buyer","confirmed":True},format="json")
    assert d.status_code==200,d.json()
    client=Client.objects.get(pk=d.json()["client_id"])
    assert client.is_buyer and not client.is_tenant and not client.is_landlord
    set_plan(org,max_clients=1)
    r=prospect(c,org,b);pk=r.json()["id"];move(c,org,"prospect",pk,"qualified")
    assert c.post(base(org)+f"prospect/{pk}/convert/",{"role":"tenant","confirmed":True},format="json").status_code==400

def test_visits_conflict_and_history(setup):
    user,org,other,outside,p=setup;c=session(user);b=p.branch
    m=org.memberships.get(user=user);pr=prospect(c,org,b,assignee_id=m.pk).json()
    at=timezone.now()+timedelta(days=1)
    d={"property_id":p.pk,"prospect_id":pr["id"],"assignee_id":m.pk,"due_at":at.isoformat()}
    r=create(c,org,"visit",b,**d);assert r.status_code==201,r.json()
    assert create(c,org,"visit",b,**d).status_code==400
    assert move(c,org,"prospect",pr["id"],"lost").status_code==400
    assert move(c,org,"visit",r.json()["id"],"done").status_code==200
    assert create(c,org,"visit",b,**d).status_code==201
    assert create(c,org,"visit",b,**{**d,"due_at":(timezone.now()-timedelta(days=1)).isoformat()}).status_code==400

def test_maintenance_expense_link_and_void(setup):
    user,org,other,outside,p=setup;c=session(user);b=p.branch
    provider=c.post(base(org)+"providers/",{"name":"Technicien test","trade":"Plomberie"},format="json");assert provider.status_code==201,provider.json()
    r=create(c,org,"maintenance",b,property_id=p.pk,provider_id=provider.json()["id"],estimate_xof=20000);assert r.status_code==201,r.json()
    pk=r.json()["id"];path=base(org)+f"maintenance/{pk}/expenses/"
    assert Entry.objects.count()==0
    assert manual(c,org,b,"opening",50000,method="om").status_code==201
    expense=manual(c,org,b,"expense",15000,method="om");assert expense.status_code==201,expense.json()
    eid=expense.json()["id"]
    assert c.post(path,{"expense_id":eid,"confirmed":True},format="json").status_code==404
    assert decide(c,org,eid,"approve").status_code==200
    assert c.post(path,{"expense_id":eid,"confirmed":False},format="json").status_code==400
    assert c.post(path,{"expense_id":eid,"confirmed":True},format="json").json()["actual_xof"]==15000
    assert c.post(path,{"expense_id":eid,"confirmed":True},format="json").status_code==200
    assert Entry.objects.count()==2 and ExpenseLink.objects.count()==1
    second=create(c,org,"maintenance",b,property_id=p.pk).json()
    assert c.post(base(org)+f"maintenance/{second['id']}/expenses/",{"expense_id":eid,"confirmed":True},format="json").status_code==400
    assert move(c,org,"maintenance",pk,"cancelled").status_code==400
    assert move(c,org,"maintenance",pk,"in_progress").status_code==200
    assert move(c,org,"maintenance",pk,"resolved").status_code==200
    assert move(c,org,"maintenance",pk,"done").status_code==200
    assert decide(c,org,eid,"reverse","Correction").status_code==200
    assert c.get(base(org)+f"maintenance/{pk}/").json()["actual_xof"]==0
    assert Entry.objects.count()==3

def test_maintenance_director_validation_and_provider_scope(setup):
    user,org,other,outside,p=setup;c=session(user);b=p.branch;e,m,r=agent(org,b,p,"maintenance.manage")
    o=create(c,org,"maintenance",b,property_id=p.pk,assignee_id=m.pk);assert o.status_code==201,o.json()
    pk=o.json()["id"];ec=session(e)
    assert move(ec,org,"maintenance",pk,"in_progress").status_code==200
    assert move(ec,org,"maintenance",pk,"resolved").status_code==200
    assert move(ec,org,"maintenance",pk,"done").status_code==403
    assert move(c,org,"maintenance",pk,"done").status_code==200
    assert ec.post(base(org)+"providers/",{"name":"Test","trade":"Plombier"},format="json").status_code==403

def test_cross_branch_and_report(setup):
    user,org,other,outside,p=setup;c=session(user);b=p.branch
    branch=Branch.objects.create(organization=org,name="Second")
    assert create(c,org,"task",branch,property_id=p.pk).status_code==404
    r=create(c,org,"task",b,title="=SUM(1,2) <script>test</script>");assert r.status_code==201
    assert c.get(base(org)+"task/overview/").json()["total"]==1
    html=c.get(base(org)+"task/report/");assert html.status_code==200 and b"&lt;script&gt;" in html.content and b"<script>" not in html.content
    excel=c.get(base(org)+"task/report/?export=xlsx");assert excel.status_code==200
    with ZipFile(BytesIO(excel.content)) as z: assert b"<f>" not in z.read("xl/worksheets/sheet1.xml")

def test_evidence_private_and_quota(setup):
    from django.core.files.uploadedfile import SimpleUploadedFile
    user,org,other,outside,p=setup;c=session(user);b=p.branch
    pk=create(c,org,"maintenance",b,property_id=p.pk).json()["id"]
    path=base(org)+f"maintenance/{pk}/evidence/"
    def upload(content):
        return c.post(path,{"label":"Devis","file":SimpleUploadedFile("devis.pdf",content,content_type="application/pdf")},format="multipart")
    set_plan(org,max_documents=1)
    assert upload(b"invalid").status_code==400
    r=upload(b"%PDF-1.4\nTest");assert r.status_code==201,r.json()
    assert upload(b"%PDF-1.4\nOther").status_code==400
    url=path+str(r.json()["id"])+"/"
    assert c.get(url).status_code==200
    assert c.get(url)["Content-Disposition"].startswith("attachment")
    assert session(other).get(url).status_code==404
    assert c.get(path).json()[0]["label"]=="Devis"

def test_performance_is_director_only(setup):
    user,org,other,outside,p=setup;c=session(user);b=p.branch
    e,m,r=agent(org,b,p)
    pk=create(c,org,"task",b,assignee_id=m.pk).json()["id"]
    assert move(c,org,"task",pk,"done").status_code==200
    assert create(c,org,"task",b,assignee_id=m.pk,due_at=(timezone.now()-timedelta(days=1)).isoformat()).status_code==201
    response=c.get(base(org)+"task/performance/")
    assert response.status_code==200,response.json()
    row=response.json()["items"][0]
    assert row["id"]==m.pk and row["total"]==2 and row["done"]==1 and row["overdue"]==1
    assert session(e).get(base(org)+"task/performance/").status_code==403
