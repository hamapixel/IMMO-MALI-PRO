import uuid
from datetime import timedelta
import pytest
from django.utils import timezone
from rentals.test_rentals import setup, session, User, PASSWORD, op
from clientportal.models import AccessGrant
from platformops.models import Plan, Subscription
from rentals.models import Operation
from cashbook.models import Entry
from .models import PaymentIntent

pytestmark = pytest.mark.django_db
ROOT = "/api/v1/payments/"

def key():
    return str(uuid.uuid4())

def test_subscription_server_price_and_idempotency(setup):
    user,org,other,outside,lease=setup
    plan=Plan.objects.create(name="P18 test",monthly_xof=25000,annual_xof=250000,published=True)
    path=ROOT+f"subscriptions/{org.pk}/prepare/"
    payload={"plan_id":plan.pk,"billing":"monthly","request_key":key(),"amount_xof":1}
    c=session(user)
    result=c.post(path,payload,format="json")
    assert result.status_code==200,result.content
    d=result.json()
    assert d["amount_xof"]==25000 and d["beneficiary"]=="platform"
    assert d["checkout_enabled"] is False and d["state"]=="draft"
    assert c.post(path,payload,format="json").json()["id"]==d["id"]
    assert c.post(path,{**payload,"billing":"annual"},format="json").status_code==400
    assert c.post(path,{**payload,"request_key":key()},format="json").status_code==400
    assert session(other).post(path,payload,format="json").status_code==404
    assert session(user,False).post(path,payload,format="json").status_code==403
    assert session(other).get(ROOT+f"intents/{d['id']}/").status_code==404
    assert PaymentIntent.objects.count()==1
    assert Subscription.objects.count()==0 and Entry.objects.count()==0

def test_expired_intent_can_be_replaced(setup):
    user,org,_,_,_=setup
    plan=Plan.objects.create(name="Expiration",monthly_xof=10000,published=True)
    c=session(user);path=ROOT+f"subscriptions/{org.pk}/prepare/"
    payload={"plan_id":plan.pk,"billing":"monthly","request_key":key()}
    d=c.post(path,payload,format="json").json()
    PaymentIntent.objects.filter(pk=d["id"]).update(expires_at=timezone.now()-timedelta(seconds=1))
    assert c.get(ROOT+f"intents/{d['id']}/").json()["state"]=="expired"
    assert c.post(path,payload,format="json").json()["state"]=="expired"
    fresh=c.post(path,{**payload,"request_key":key()},format="json")
    assert fresh.status_code==200 and fresh.json()["id"]!=d["id"]

def test_rent_only_authorized_tenant_and_remaining_balance(setup):
    director,org,other,_,lease=setup
    due=lease.rent_dues.get()
    assert op(session(director),org,lease,"rent",10000,due_id=due.pk).status_code==201
    account=User.objects.create_user(username="payer18",password=PASSWORD)
    now=timezone.now()
    grant=AccessGrant.objects.create(client=lease.tenant,user=account,token_digest="a"*64,state="active",expires_at=now+timedelta(days=1),issued_by=director,claimed_at=now,approved_at=now)
    path=ROOT+f"rent/{grant.pk}/prepare/"
    payload={"due_id":due.pk,"request_key":key(),"amount_xof":1}
    c=session(account)
    assert session(other).post(path,payload,format="json").status_code==404
    assert c.post(path,{**payload,"due_id":99999999},format="json").status_code==404
    count=Entry.objects.count()
    res=c.post(path,payload,format="json")
    assert res.status_code==200,res.content
    assert res.json()["amount_xof"]==25000 and res.json()["beneficiary"]=="organization"
    assert c.post(path,payload,format="json").json()["id"]==res.json()["id"]
    assert Operation.objects.count()==1 and Entry.objects.count()==count
    grant.state="revoked";grant.revoked_at=now;grant.save()
    assert c.post(path,payload,format="json").status_code==404
