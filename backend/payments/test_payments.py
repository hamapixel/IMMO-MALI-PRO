import uuid
from datetime import timedelta
import pytest
from django.utils import timezone
from rentals.test_rentals import setup, session, op
from platformops.models import Plan, Subscription
from rentals.models import Operation
from cashbook.models import Entry
from .models import PaymentIntent, SandboxCheckout
from . import saspay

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

def test_rent_online_disabled_manual_payment_preserved(setup):
    director,org,other,_,lease=setup
    due=lease.rent_dues.get()
    c=session(director)
    assert c.post(ROOT+"rent/1/prepare/",{"due_id":due.pk,"request_key":key()},format="json").status_code==404
    assert op(c,org,lease,"rent",10000,due_id=due.pk).status_code==201
    assert Operation.objects.count()==1 and PaymentIntent.objects.count()==0

def test_sandbox_checkout_retry_and_confirmation(setup,settings,monkeypatch):
    user,org,other,_,_=setup
    settings.DEBUG=True
    settings.SASPAY_SANDBOX_ENABLED=True
    settings.SASPAY_SANDBOX_CHECKOUT_CONFIRMED=True
    settings.SASPAY_LIVE_ENABLED=False
    user.email="sandbox@example.invalid"
    user.save(update_fields=["email"])
    settings.SASPAY_API_KEY="sk_test_example"
    plan=Plan.objects.create(name="Sandbox",monthly_xof=12000,published=True)
    c=session(user)
    payload={"plan_id":plan.pk,"billing":"monthly","request_key":key()}
    path=ROOT+f"subscriptions/{org.pk}/prepare/"
    d=c.post(path,payload,format="json").json()
    assert d["checkout_enabled"] is True
    url=ROOT+f"intents/{d['id']}/sandbox/"
    calls=[]
    token=str(uuid.uuid4())
    def create(intent):
        calls.append(intent.pk)
        return token,"https://sandbox-checkout.saspay.me/checkout/test"
    monkeypatch.setattr(saspay,"create_invoice",create)
    assert session(other).post(url+"start/",{},format="json").status_code==404
    assert c.post(url+"start/",{},format="json").json()["state"]=="pending"
    assert c.post(url+"start/",{},format="json").json()["state"]=="pending"
    assert len(calls)==1
    PaymentIntent.objects.filter(pk=d["id"]).update(expires_at=timezone.now()-timedelta(seconds=1))
    assert c.post(path,{**payload,"request_key":key()},format="json").status_code==400
    monkeypatch.setattr(saspay,"confirm_invoice",lambda token,intent:"completed")
    confirmed=c.post(url+"refresh/",{},format="json").json()
    assert confirmed["state"]=="completed" and confirmed["accounting_applied"] is False
    assert confirmed["amount_xof"]==12000 and confirmed["organization_id"]==str(org.pk)
    assert Subscription.objects.count()==0 and Entry.objects.count()==0
    monkeypatch.setattr(saspay,"confirm_invoice",lambda token,intent:"pending")
    assert c.post(url+"refresh/",{},format="json").json()["state"]=="completed"

def test_sandbox_disabled_and_uncertain_creation(setup,settings,monkeypatch):
    user,org,_,_,_=setup
    plan=Plan.objects.create(name="Uncertain",monthly_xof=10000,published=True)
    c=session(user)
    d=c.post(ROOT+f"subscriptions/{org.pk}/prepare/",{"plan_id":plan.pk,"billing":"monthly","request_key":key()},format="json").json()
    path=ROOT+f"intents/{d['id']}/sandbox/start/"
    settings.SASPAY_SANDBOX_ENABLED=False
    assert c.post(path,{},format="json").status_code==503
    assert SandboxCheckout.objects.count()==0
    settings.DEBUG=True
    settings.SASPAY_SANDBOX_ENABLED=True
    settings.SASPAY_SANDBOX_CHECKOUT_CONFIRMED=True
    settings.SASPAY_LIVE_ENABLED=False
    user.email="sandbox@example.invalid"
    user.save(update_fields=["email"])
    settings.SASPAY_API_KEY="sk_test_example"
    def fail(intent):
        raise saspay.ProviderUnavailable()
    monkeypatch.setattr(saspay,"create_invoice",fail)
    assert c.post(path,{},format="json").status_code==503
    assert c.post(path,{},format="json").json()["state"]=="unknown"
    assert SandboxCheckout.objects.count()==1

def test_provider_rejects_mismatched_amount(setup):
    user,org,_,_,_=setup
    plan=Plan.objects.create(name="Amount check",monthly_xof=10000,published=True)
    d=session(user).post(ROOT+f"subscriptions/{org.pk}/prepare/",{"plan_id":plan.pk,"billing":"monthly","request_key":key()},format="json").json()
    intent=PaymentIntent.objects.get(pk=d["id"])
    data={"id":str(uuid.uuid4()),"currency":"XOF","amount":"1.00","metadata":{"intent_id":str(intent.pk)}}
    with pytest.raises(saspay.ProviderUnavailable):
        saspay.validate(data,intent)
    data["amount"]="10000.00"
    assert saspay.validate(data,intent)==data["id"]

def test_subscription_history_is_private(setup):
    user,org,other,outside,_=setup
    plan=Plan.objects.create(name="History",monthly_xof=9000,published=True)
    c=session(user)
    path=ROOT+f"subscriptions/{org.pk}/"
    res=c.post(path+"prepare/",{"plan_id":plan.pk,"billing":"monthly","request_key":key()},format="json")
    assert res.status_code==200
    response=c.get(path+"history/")
    assert response.status_code==200
    row=response.json()["items"][0]
    assert row["id"]==res.json()["id"] and row["amount_xof"]==9000
    assert row["billing"]=="monthly" and row["checkout"] is None
    assert "request_key" not in row
    assert session(other).get(path+"history/").status_code==404
    assert session(other).get(ROOT+f"subscriptions/{outside.pk}/history/").json()["count"]==0


def test_sandbox_probe_never_posts_or_exposes_results(settings, monkeypatch):
    from io import BytesIO
    from django.core.management import call_command
    from django.core.management.base import CommandError
    from io import StringIO
    settings.DEBUG=True
    settings.SASPAY_API_KEY="sk_test_example"
    settings.SASPAY_LIVE_ENABLED=False
    settings.SASPAY_SANDBOX_ENABLED=False
    settings.SASPAY_SANDBOX_CHECKOUT_CONFIRMED=False
    calls=[]
    class Opener:
        def open(self, req, timeout):
            calls.append((req.full_url, req.get_method(), req.data))
            return BytesIO(b'{"success":true,"data":{"count":1,"next":null,"previous":null,"results":[{"customer_email":"private@example.invalid"}]},"code":200}')
    monkeypatch.setattr(saspay,"build_opener",lambda *args:Opener())
    output=StringIO()
    call_command("check_saspay_sandbox",stdout=output)
    assert calls==[("https://sandbox-api.saspay.me/api/v1/checkout-sessions/?page_size=1","GET",None)]
    assert "private@example.invalid" not in output.getvalue()
    assert "sk_test_" not in output.getvalue()
    assert not saspay.enabled()
    settings.SASPAY_SANDBOX_ENABLED=True
    assert not saspay.enabled()
    settings.SASPAY_SANDBOX_CHECKOUT_CONFIRMED=True
    assert saspay.enabled()
    settings.SASPAY_LIVE_ENABLED=True
    assert not saspay.enabled()
    with pytest.raises(CommandError):
        call_command("check_saspay_sandbox")
    assert len(calls)==1


def test_sandbox_checkout_requires_provider_confirmation_gate(settings):
    settings.DEBUG=True
    settings.SASPAY_API_KEY="sk_test_example"
    settings.SASPAY_LIVE_ENABLED=False
    settings.SASPAY_SANDBOX_ENABLED=True
    settings.SASPAY_SANDBOX_CHECKOUT_CONFIRMED=False
    assert not saspay.enabled()
    with pytest.raises(saspay.ProviderUnavailable):
        saspay.request_json(payload={"amount":"1000.00"})


@pytest.mark.parametrize("code",[401,403,404,429,503,302])
def test_sandbox_probe_reports_only_http_status(settings,monkeypatch,code):
    from io import BytesIO
    from urllib.error import HTTPError
    from django.core.management import call_command
    from django.core.management.base import CommandError
    settings.DEBUG=True
    settings.SASPAY_API_KEY="sk_test_private"
    settings.SASPAY_LIVE_ENABLED=False
    class Opener:
        def open(self,req,timeout):
            assert req.get_method()=="GET"
            raise HTTPError(req.full_url,code,"sk_test_private",{},BytesIO(b"private response"))
    monkeypatch.setattr(saspay,"build_opener",lambda *args:Opener())
    with pytest.raises(CommandError) as error:
        call_command("check_saspay_sandbox")
    assert f"HTTP {code}" in str(error.value)
    assert "sk_test_private" not in str(error.value)
    assert "private response" not in str(error.value)


@pytest.mark.parametrize("envelope",[
    {"success":False,"code":200,"data":{"count":0,"results":[]}},
    {"success":True,"code":403,"data":{"count":0,"results":[]}},
    {"success":True,"code":200,"data":[]},
    {"success":"true","code":200,"data":{}},
    {"success":True,"data":{}},
    {"success":True,"code":"200","data":{}},
])
def test_provider_envelope_rejects_invalid_success(envelope):
    with pytest.raises(ValueError):
        saspay.unwrap_response(envelope)


def test_provider_envelope_accepts_success_and_documented_bare_object():
    detail={"id":str(uuid.uuid4()),"status":"PENDING"}
    assert saspay.unwrap_response({"success":True,"code":201,"data":detail})==detail
    assert saspay.unwrap_response(detail)==detail


@pytest.mark.parametrize("host,accepted",[
    ("sandbox-checkout.saspay.me",True),
    ("pay.saspay.me",False),
    ("sandbox-checkout.saspay.me.evil.invalid",False),
])
def test_sandbox_checkout_host_isolated(monkeypatch,settings,host,accepted):
    settings.PUBLIC_APP_URL="http://localhost:8040"
    from types import SimpleNamespace
    intent=SimpleNamespace(pk=uuid.uuid4(),amount_xof=1000,expires_at=timezone.now()+timedelta(minutes=30),
        payer=SimpleNamespace(email="test@example.invalid",display_name="Test"),
        organization=SimpleNamespace(name="Test"))
    identifier=str(uuid.uuid4())
    url=f"https://{host}/checkout/test"
    def response(path="",payload=None):
        assert payload["country"]=="ML"
        assert payload["return_url"]==f"http://localhost:8040/?sandbox_return={intent.pk}"
        return {"id":identifier,"currency":"XOF","amount":"1000.00","metadata":{"intent_id":str(intent.pk)},"status":"PENDING","checkout_url":url}
    monkeypatch.setattr(saspay,"request_json",response)
    if accepted:
        assert saspay.create_invoice(intent)==(identifier,url)
    else:
        with pytest.raises(saspay.ProviderUnavailable):
            saspay.create_invoice(intent)


@pytest.mark.parametrize("url,allowed",[
    ("https://sandbox-checkout.saspay.me/example-slug",True),
    ("https://sandbox-checkout.saspay.me/checkout/test",True),
    ("https://sandbox-checkout.saspay.me/",False),
    ("https://pay.saspay.me/example-slug",False),
    ("https://sandbox-checkout.saspay.me.evil.invalid/example-slug",False),
    ("http://sandbox-checkout.saspay.me/example-slug",False),
    ("https://sandbox-checkout.saspay.me/example-slug?redirect=elsewhere",False),
])
def test_sandbox_route_validation(url,allowed):
    if allowed:
        assert saspay.sandbox_checkout_url({"checkout_url":url})==url
    else:
        with pytest.raises(saspay.ProviderUnavailable):
            saspay.sandbox_checkout_url({"checkout_url":url})


def test_recover_existing_sandbox_session_without_creation(setup,settings,monkeypatch):
    from django.core.management import call_command
    from io import StringIO
    user,org,*_=setup
    settings.DEBUG=True
    settings.SASPAY_SANDBOX_ENABLED=True
    settings.SASPAY_SANDBOX_CHECKOUT_CONFIRMED=True
    settings.SASPAY_LIVE_ENABLED=False
    settings.SASPAY_API_KEY="sk_test_example"
    plan=Plan.objects.create(name="Recover sandbox",monthly_xof=12500,published=True)
    response=session(user).post(ROOT+f"subscriptions/{org.pk}/prepare/",{"plan_id":plan.pk,"billing":"monthly","request_key":key()},format="json")
    intent=PaymentIntent.objects.get(pk=response.json()["id"])
    checkout=SandboxCheckout.objects.create(intent=intent,state="unknown")
    token=str(uuid.uuid4())
    detail={"id":token,"currency":"XOF","amount":"12500.00","metadata":{"intent_id":str(intent.pk)},"status":"PENDING","checkout_url":"https://sandbox-checkout.saspay.me/example-slug"}
    calls=[]
    def provider(path="",payload=None,diagnostic=False):
        assert payload is None
        calls.append(path)
        if path.startswith("?"):
            return {"results":[detail],"next":None,"count":1}
        if path.endswith("/status/"):
            return {"id":token,"status":"PENDING"}
        assert path==token+"/"
        return detail
    monkeypatch.setattr(saspay,"_request_json",provider)
    output=StringIO()
    call_command("inspect_saspay_sandbox",stdout=output)
    checkout.refresh_from_db()
    assert checkout.state=="unknown"
    call_command("inspect_saspay_sandbox","--recover",stdout=output)
    checkout.refresh_from_db()
    assert checkout.state=="pending" and checkout.token==token and checkout.checkout_url==detail["checkout_url"]
    assert "Sessions récupérées : 1" in output.getvalue()
    assert "example-slug" not in output.getvalue()
    assert not Subscription.objects.exists() and not Entry.objects.exists()
    before=len(calls)
    call_command("inspect_saspay_sandbox","--recover",stdout=output)
    assert len(calls)==before
    assert SandboxCheckout.objects.count()==1


@pytest.mark.parametrize("terminal", ["completed", "cancelled", "failed"])
def test_sandbox_can_choose_same_plan_again_after_terminal_checkout(setup, terminal):
    user,org,_,_,_=setup
    plan=Plan.objects.create(name="Repeat Pro",monthly_xof=12500,annual_xof=125000,published=True)
    alternative=Plan.objects.create(name="Alternative Premium",monthly_xof=25000,annual_xof=250000,published=True)
    c=session(user)
    path=ROOT+f"subscriptions/{org.pk}/prepare/"
    payload={"plan_id":plan.pk,"billing":"annual","request_key":key()}
    first=c.post(path,payload,format="json")
    assert first.status_code==200
    intent_id=first.json()["id"]
    SandboxCheckout.objects.create(intent_id=intent_id,state=terminal)
    other=c.post(path,{"plan_id":alternative.pk,"billing":"annual","request_key":key()},format="json")
    assert other.status_code==200
    SandboxCheckout.objects.create(intent_id=other.json()["id"],state="pending")
    again=c.post(path,{**payload,"request_key":key()},format="json")
    assert again.status_code==200,again.content
    assert again.json()["id"]!=intent_id and again.json()["amount_xof"]==125000
    assert PaymentIntent.objects.get(pk=intent_id).state=="expired"
    assert SandboxCheckout.objects.get(intent_id=intent_id).state==terminal
    assert c.post(path,payload,format="json").json()["id"]==intent_id
    history=c.get(ROOT+f"subscriptions/{org.pk}/history/").json()["items"]
    assert any(row["id"]==intent_id and row["checkout"]["state"]==terminal for row in history)
    assert not Subscription.objects.exists() and not Entry.objects.exists()
