import uuid
from datetime import timedelta
import pytest
from django.utils import timezone
from rentals.test_rentals import setup, session
from platformops.models import Plan, Subscription
from cashbook.models import Entry
from .models import LiveSubscriptionCheckout
from . import live
from .tasks import reconcile_live

pytestmark = pytest.mark.django_db
ROOT = "/api/v1/payments/"


@pytest.fixture
def configured(settings, monkeypatch):
    settings.DEBUG = False
    settings.SASPAY_LIVE_ENABLED = True
    settings.SASPAY_LIVE_KEY = "sk_live_test_placeholder"
    settings.SASPAY_MERCHANT_ID = str(uuid.uuid4())
    settings.SASPAY_PUBLIC_ORIGIN = "https://immo.example.com"
    monkeypatch.setattr("payments.views.rate_allowed", lambda *args, **kwargs: True)
    return settings.SASPAY_MERCHANT_ID


def test_live_disabled_by_default(setup, settings, monkeypatch):
    user, org, *_ = setup
    settings.SASPAY_LIVE_ENABLED = False
    monkeypatch.setattr("payments.views.rate_allowed", lambda *args, **kwargs: True)
    c = session(user)
    assert c.get(ROOT + f"subscriptions/{org.pk}/live/history/").json()["enabled"] is False
    assert c.post(ROOT + f"subscriptions/{org.pk}/live/start/", {"plan_id": 1, "billing": "annual", "request_key": str(uuid.uuid4())}, format="json").status_code == 503
    assert not LiveSubscriptionCheckout.objects.exists()


def test_live_annual_activation_is_verified_and_idempotent(setup, configured, monkeypatch):
    user, org, other, _, _ = setup
    user.email = "owner@example.com"
    user.save(update_fields=["email"])
    plan = Plan.objects.create(name="Premium live", monthly_xof=25000, annual_xof=250000, published=True)
    existing_end = timezone.localdate() + timedelta(days=15)
    Subscription.objects.create(organization=org, plan=plan, starts_on=timezone.localdate(), ends_on=existing_end)
    provider_id, txn = str(uuid.uuid4()), str(uuid.uuid4())
    calls = []
    remote = {}
    def provider(path="", payload=None):
        if payload:
            calls.append(payload)
            assert payload["amount"] == "250000.00"
            assert payload["return_url"].startswith("https://immo.example.com/?payment_return=")
            remote.update(id=provider_id, merchant=configured, currency="XOF", amount="250000.00", metadata=payload["metadata"], status="PENDING", checkout_url="https://pay.saspay.me/checkout/example")
        if path.endswith('/status/'):
            return {'id':remote['id'],'status':remote['status'],'transaction_id':remote.get('transaction'),'transaction_status':remote.get('transaction_status')}
        return dict(remote)
    monkeypatch.setattr(live, "provider", provider)
    c = session(user)
    url = ROOT + f"subscriptions/{org.pk}/live/start/"
    payload = {"plan_id": plan.pk, "billing": "annual", "request_key": str(uuid.uuid4()), "amount_xof": 1}
    a = c.post(url, payload, format="json")
    assert a.status_code == 200, a.content
    p = a.json()
    assert p["amount_xof"] == 250000 and p["state"] == "pending" and not p["accounting_applied"]
    assert c.post(url, payload, format="json").json()["id"] == p["id"]
    assert c.post(url, {**payload, "request_key": str(uuid.uuid4())}, format="json").json()["id"] == p["id"]
    assert len(calls) == 1
    refresh = ROOT + f"live/{p['id']}/refresh/"
    assert session(other).post(refresh, {}, format="json").status_code == 404
    assert session(user, False).post(refresh, {}, format="json").status_code == 403
    assert c.post(refresh, {}, format="json").json()["state"] == "pending"
    remote.update(status="PAID", transaction=txn, paid_at=timezone.now().isoformat(), amount="1.00")
    assert c.post(refresh, {}, format="json").status_code == 503
    assert Subscription.objects.get(organization=org).ends_on == existing_end
    remote["amount"] = "250000.00"
    remote["transaction_status"] = "FAILED"
    assert c.post(refresh, {}, format="json").status_code == 503
    assert Subscription.objects.get(organization=org).ends_on == existing_end
    remote["transaction_status"] = "SUCCESS"
    # Automatic server reconciliation does not depend on a browser return.
    reconcile_live()
    result = c.post(refresh, {}, format="json").json()
    assert result["state"] == "completed" and result["accounting_applied"] is True
    from dateutil.relativedelta import relativedelta
    expected = existing_end + timedelta(days=1) + relativedelta(months=12) - timedelta(days=1)
    assert Subscription.objects.get(organization=org).ends_on == expected
    assert Subscription.objects.get(organization=org).billing == "annual"
    assert c.get(f"/api/v1/platform/my/{org.pk}/plan/").json()["subscription"]["billing"] == "annual"
    assert c.post(refresh, {}, format="json").json()["accounting_applied"] is True
    assert Subscription.objects.get(organization=org).ends_on == expected
    assert not Entry.objects.exists()


def test_live_ambiguous_create_never_retries_provider(setup, configured, monkeypatch):
    user, org, *_ = setup
    user.email = "owner@example.com"
    user.save(update_fields=["email"])
    plan = Plan.objects.create(name="Live uncertain", monthly_xof=10000, published=True)
    calls = []
    def fail(*args, **kwargs):
        calls.append(1)
        raise live.ProviderUnavailable()
    monkeypatch.setattr(live, "provider", fail)
    c = session(user)
    url = ROOT + f"subscriptions/{org.pk}/live/start/"
    payload = {"plan_id": plan.pk, "billing": "monthly", "request_key": str(uuid.uuid4())}
    assert c.post(url, payload, format="json").status_code == 503
    assert c.post(url, payload, format="json").json()["state"] == "unknown"
    assert len(calls) == 1
    assert not Subscription.objects.filter(organization=org).exists()


def test_live_transport_normalizes_success_envelope(configured, monkeypatch):
    from io import BytesIO
    import json
    class Opener:
        def open(self, req, timeout):
            assert req.get_method() == "GET"
            assert req.full_url.startswith("https://api.saspay.me/")
            return BytesIO(json.dumps({"success":True,"code":200,"data":{"status":"PENDING"}}).encode())
    monkeypatch.setattr(live,"build_opener",lambda *args:Opener())
    assert live.provider(str(uuid.uuid4())+"/")=={"status":"PENDING"}


def test_live_rejects_incompatible_plan_before_provider_call(setup, configured, monkeypatch):
    user, org, *_ = setup
    user.email = "owner@example.com"
    user.save(update_fields=["email"])
    plan = Plan.objects.create(name="Insufficient capacity", monthly_xof=5000, published=True, max_roles=0)
    def unexpected(*args, **kwargs):
        pytest.fail("Provider must not be called for incompatible capacity")
    monkeypatch.setattr(live, "provider", unexpected)
    c = session(user)
    response = c.post(ROOT+f"subscriptions/{org.pk}/live/start/", {"plan_id":plan.pk,"billing":"monthly","request_key":str(uuid.uuid4())},format="json")
    assert response.status_code == 400
    assert not LiveSubscriptionCheckout.objects.exists()


@pytest.mark.parametrize("remote_status", ["PENDING", "FAILED", "EXPIRED", "CANCELLED", "PAID"])
def test_switch_offer_reconciles_previous_checkout_without_double_charge(setup, configured, monkeypatch, remote_status):
    user, org, *_ = setup
    user.email = "owner@example.com"
    user.save(update_fields=["email"])
    pro = Plan.objects.create(name="Switch Pro", monthly_xof=12500, annual_xof=125000, published=True)
    premium = Plan.objects.create(name="Switch Premium", monthly_xof=25000, annual_xof=250000, published=True)
    remote = {}
    posts = []
    def provider(path="", payload=None):
        if payload is not None:
            ident = str(uuid.uuid4())
            item = {"id":ident,"merchant":configured,"currency":"XOF","amount":payload["amount"],"metadata":payload["metadata"],"status":"PENDING","checkout_url":"https://pay.saspay.me/checkout/example"}
            remote[ident] = item
            posts.append(ident)
            return dict(item)
        ident = path.split("/")[0]
        item = remote[ident]
        if path.endswith("/status/"):
            return {"id":ident,"status":item["status"],"transaction_status":item.get("transaction_status"),"transaction_id":item.get("transaction")}
        return dict(item)
    monkeypatch.setattr(live,"provider",provider)
    c = session(user)
    url = ROOT + f"subscriptions/{org.pk}/live/start/"
    first = c.post(url,{"plan_id":pro.pk,"billing":"annual","request_key":str(uuid.uuid4())},format="json")
    assert first.status_code == 200,first.content
    remote[posts[0]]["status"] = remote_status
    if remote_status == "PAID":
        remote[posts[0]].update(transaction=str(uuid.uuid4()),transaction_status="SUCCESS",paid_at=timezone.now().isoformat())
    second = c.post(url,{"plan_id":premium.pk,"billing":"monthly","request_key":str(uuid.uuid4())},format="json")
    if remote_status in ("FAILED","EXPIRED","CANCELLED"):
        assert second.status_code == 200,second.content
        assert second.json()["plan_id"] == premium.pk and second.json()["billing"] == "monthly"
        assert len(posts) == 2
        assert LiveSubscriptionCheckout.objects.get(pk=first.json()["id"]).state == "cancelled"
        assert not Subscription.objects.filter(organization=org).exists()
    else:
        assert second.status_code == 400,second.content
        assert len(posts) == 1
        assert Subscription.objects.filter(organization=org,plan=pro).exists() == (remote_status == "PAID")
    assert not Entry.objects.exists()

    if remote_status == "PAID":
        original = Subscription.objects.get(organization=org)
        assert original.paid_periods[0]["amount"] == 125000
        # Price increases must not retroactively increase the customer's credit.
        pro.monthly_xof = 15000
        pro.annual_xof = 150000
        pro.save(update_fields=["monthly_xof", "annual_xof"])
        next_payment = c.post(url,{"plan_id":premium.pk,"billing":"monthly","request_key":str(uuid.uuid4())},format="json")
        assert next_payment.status_code == 200,next_payment.content
        assert next_payment.json()["amount_xof"] == 25000
        remote[posts[-1]].update(status="PAID",transaction=str(uuid.uuid4()),transaction_status="SUCCESS",paid_at=timezone.now().isoformat())
        refreshed = c.post(ROOT+f"live/{next_payment.json()['id']}/refresh/",{},format="json")
        assert refreshed.status_code == 200,refreshed.content
        assert refreshed.json()["accounting_applied"]
        subscription = Subscription.objects.get(organization=org)
        assert subscription.plan_id == premium.pk and subscription.billing == "monthly"
        assert subscription.paid_periods[0]["amount"] == 150000
        from dateutil.relativedelta import relativedelta
        today = timezone.localdate()
        days = (today + relativedelta(months=1) - today).days
        assert subscription.ends_on == today + timedelta(days=days*6-1)
        assert c.get(f"/api/v1/platform/my/{org.pk}/plan/").json()["subscription"]["remaining_paid_xof"] == 150000
        assert not Entry.objects.exists()
