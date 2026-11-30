from datetime import timedelta
from io import BytesIO
from importlib import import_module
from types import SimpleNamespace
import uuid
from zipfile import ZipFile
import pytest
from django.apps import apps
from django.db import connection
from django.utils import timezone
from rentals.test_rentals import setup, session, op, void, User, PASSWORD
from rentals.models import Operation
from organizations.models import Membership
from properties.models import Branch
from .models import Entry, CashDay, ManualOperation
from .services import balance

pytestmark=pytest.mark.django_db

def base(org): return f"/api/v1/cash/{org.pk}/"
def branch_url(org,b): return base(org)+f"branches/{b.pk}/"
def manual(c,org,b,kind,amount,**extra):
    category={"income":"other_income","expense":"maintenance","transfer":"transfer","opening":"opening"}[kind]
    return c.post(branch_url(org,b)+"manual/",{"kind":kind,"amount":amount,"method":"cash","category":category,"note":"Test", "request_key":str(uuid.uuid4()),**extra},format="json")
def count(c,org,b,action,n,reason=""):
    return c.post(branch_url(org,b)+action+"/",{"count":n,"reason":reason},format="json")
def decide(c,org,pk,action,reason=""):
    return c.post(base(org)+f"manual/{pk}/decision/",{"action":action,"reason":reason},format="json")

def test_rental_postings_and_corrections_are_not_duplicate_receipts(setup):
    user,org,_,_,l=setup;c=session(user);b=l.property.branch;due=l.rent_dues.get()
    key=str(uuid.uuid4())
    p=op(c,org,l,"rent",17500,due_id=due.pk,request_key=key)
    assert p.status_code==201,p.json()
    assert op(c,org,l,"rent",17500,due_id=due.pk,request_key=key).status_code==200
    assert op(c,org,l,"advance",70000).status_code==201
    assert op(c,org,l,"deposit",35000).status_code==201
    assert op(c,org,l,"apply",17500,due_id=due.pk).status_code==201
    assert Entry.objects.count()==3
    assert balance(b,"cash")==122500
    assert void(c,org,p.json()["id"]).status_code==200
    assert Entry.objects.filter(rental_id=p.json()["id"]).count()==2
    assert balance(b,"cash")==105000
    r=c.get(base(org)+"overview/").json()
    assert r["current"]==105000 and r["inflows"]==122500 and r["outflows"]==17500
    assert next(x for x in r["breakdown"] if x["category"]=="rent")["net"]==0

def test_open_close_and_no_silent_adjustment(setup):
    user,org,_,_,l=setup;c=session(user);b=l.property.branch
    assert manual(c,org,b,"income",1000).status_code==400
    assert manual(c,org,b,"opening",50000).status_code==201
    assert manual(c,org,b,"opening",50000).status_code==400
    assert count(c,org,b,"open",49000).status_code==400
    assert count(c,org,b,"open",49000,"Comptage réel").status_code==201
    assert balance(b,"cash")==50000
    assert count(c,org,b,"open",50000).status_code==400
    assert op(c,org,l,"deposit",1000).status_code==201
    assert count(c,org,b,"close",50000).status_code==400
    closed=count(c,org,b,"close",50000,"Écart constaté")
    assert closed.status_code==200 and closed.json()["closing_difference"]==-1000
    assert balance(b,"cash")==51000
    assert op(c,org,l,"deposit",1000).status_code==400
    assert l.rent_operations.count()==1
    assert manual(c,org,b,"income",1000).status_code==400
    assert count(c,org,b,"open",51000).status_code==400
    assert c.get(branch_url(org,b)+f"days/{timezone.localdate()}/print/").status_code==200

def test_transfer_and_expense_approval(setup):
    user,org,_,_,l=setup;c=session(user);b=l.property.branch
    assert manual(c,org,b,"opening",100000).status_code==201
    assert count(c,org,b,"open",100000).status_code==201
    transfer=manual(c,org,b,"transfer",30000,destination="om")
    assert transfer.status_code==201,transfer.json()
    assert balance(b,"cash")==70000 and balance(b,"om")==30000
    assert Entry.objects.filter(manual_id=transfer.json()["id"]).count()==2
    assert manual(c,org,b,"transfer",100000,destination="bank").status_code==400
    assert manual(c,org,b,"transfer",1000,destination="cash").status_code==400
    e=manual(c,org,b,"expense",10000)
    assert e.status_code==201 and e.json()["state"]=="pending"
    assert balance(b,"cash")==70000
    assert decide(c,org,e.json()["id"],"approve").status_code==200
    assert balance(b,"cash")==60000
    assert decide(c,org,e.json()["id"],"approve").status_code==400
    assert decide(c,org,e.json()["id"],"reverse").status_code==400
    assert decide(c,org,e.json()["id"],"reverse","Erreur").status_code==200
    assert balance(b,"cash")==70000
    assert decide(c,org,transfer.json()["id"],"reverse","Correction").status_code==200
    assert balance(b,"cash")==100000 and balance(b,"om")==0
    r=c.get(base(org)+"overview/").json()
    assert r["inflows"]==10000 and r["outflows"]==10000 and r["opening_net"]==100000
    assert r["transfers_net"]==0 and r["current"]==100000

def test_branch_scope_mfa_and_expense_permissions(setup):
    user,org,other,outside,l=setup;c=session(user);b=l.property.branch
    assert session(other).get(base(org)+"overview/").status_code==404
    assert session(user,False).get(base(org)+"overview/").status_code==403
    e=User.objects.create_user(username="accountant10",password=PASSWORD)
    m=Membership.objects.create(organization=org,user=e);m.roles.add(org.roles.get(name="Comptable"))
    accountant=session(e)
    assert accountant.get(base(org)+"overview/").json()["branches"]==[]
    assert manual(accountant,org,b,"expense",1000).status_code==404
    b.members.add(m)
    assert len(accountant.get(base(org)+"overview/").json()["branches"])==1
    other_branch=Branch.objects.create(organization=org,name="Autre")
    assert accountant.get(base(org)+f"journal/?branch={other_branch.pk}").status_code==404
    assert manual(c,org,b,"opening",10000).status_code==201
    assert count(c,org,b,"open",10000).status_code==201
    e=manual(accountant,org,b,"expense",1000)
    assert e.status_code==201
    assert decide(accountant,org,e.json()["id"],"approve").status_code==403
    assert decide(c,org,e.json()["id"],"approve").status_code==200
    assert accountant.get(base(org)+"report/?export=xlsx").status_code==200

def test_backfill_is_idempotent_and_exports_safe_strings(setup):
    user,org,_,_,l=setup;c=session(user);b=l.property.branch
    old=Operation.objects.create(lease=l,request_key=uuid.uuid4(),kind="advance",amount=1000,method="om",actor=user,note="=SUM(1,2) <script>test</script>")
    migration=import_module("cashbook.migrations.0002_backfill_rentals")
    migration.forwards(apps,SimpleNamespace(connection=connection))
    migration.forwards(apps,SimpleNamespace(connection=connection))
    assert Entry.objects.filter(rental=old).count()==1 and balance(b,"om")==1000
    report=c.get(base(org)+"report/?paper=landscape")
    assert report.status_code==200 and b"size:A4 landscape" in report.content
    assert b"&lt;script&gt;" in report.content and b"<script>" not in report.content
    excel=c.get(base(org)+"report/?export=xlsx")
    assert excel.status_code==200
    with ZipFile(BytesIO(excel.content)) as z:
        sheet=z.read("xl/worksheets/sheet1.xml")
        assert b't="inlineStr"' in sheet and b"=SUM(1,2)" in sheet and b"<f>" not in sheet
    assert c.get(base(org)+"report/?start=2024-02-30").status_code==400
    assert c.get(base(org)+"journal/?method=invalid").status_code==400

def test_previous_open_day_visible_and_closable(setup):
    user,org,_,_,l=setup;c=session(user);b=l.property.branch
    previous=timezone.localdate()-timedelta(days=1)
    CashDay.objects.create(branch=b,day=previous,opening_count=0,opening_expected=0,opened_by=user)
    d=c.get(base(org)+"overview/").json()["days"][0]
    assert d["state"]=="open" and d["day"]==str(previous)
    assert count(c,org,b,"open",0).status_code==400
    assert count(c,org,b,"close",0).status_code==200
    assert count(c,org,b,"open",0).status_code==201
