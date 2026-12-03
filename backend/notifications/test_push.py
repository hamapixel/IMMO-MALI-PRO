import base64
from datetime import timedelta
import pytest
from django.utils import timezone
from rentals.test_rentals import setup, session
from .models import PushDevice,PushDelivery
from . import push,push_views
from .services import owner_notice

pytestmark=pytest.mark.django_db
PATH="/api/v1/notifications/push/device/"
def b64(value):
    return base64.urlsafe_b64encode(value).decode().rstrip("=")
PAYLOAD={"endpoint":"https://fcm.googleapis.com/fcm/send/test","keys":{"p256dh":b64(b"\x04"+b"x"*64),"auth":b64(b"x"*16)}}

def test_opt_in_disabled_by_default(setup,settings):
    user,org,_,_,_=setup
    settings.WEB_PUSH_ENABLED=False
    c=session(user)
    assert c.get(PATH).json()["enabled"] is False
    assert c.post(PATH,PAYLOAD,format="json").status_code==400
    assert PushDevice.objects.count()==0

def test_endpoint_and_device_isolation(setup,monkeypatch):
    user,org,other,_,_=setup
    monkeypatch.setattr(push_views,"enabled",lambda:True)
    c=session(user)
    for endpoint in ("http://fcm.googleapis.com/fcm/send/test","https://127.0.0.1/test","https://fcm.googleapis.com.evil.invalid/test","https://user@fcm.googleapis.com/test","https://fcm.googleapis.com:444/test"):
        assert c.post(PATH,{**PAYLOAD,"endpoint":endpoint},format="json").status_code==400
    assert c.post(PATH,PAYLOAD,format="json").status_code==200
    assert c.get(PATH).json()["registered"] is True
    assert session(other).get(PATH).json()["registered"] is False
    assert session(other).post(PATH,PAYLOAD,format="json").status_code==400
    assert session(other).delete(PATH).status_code==200
    assert PushDevice.objects.count()==1
    assert c.delete(PATH).status_code==200
    assert PushDevice.objects.count()==0

def test_dispatch_deduplicates_and_skips_expired(setup,monkeypatch):
    user,org,_,_,_=setup
    monkeypatch.setattr(push,"enabled",lambda:True)
    calls=[]
    monkeypatch.setattr(push,"deliver",lambda device:calls.append(device.pk) or "sent")
    d=PushDevice.objects.create(user=user,endpoint=PAYLOAD["endpoint"],p256dh=PAYLOAD["keys"]["p256dh"],auth=PAYLOAD["keys"]["auth"],session_digest="x"*64,expires_at=timezone.now()+timedelta(hours=1))
    owner_notice(org,"push:1","subscription","Abonnement","Nouvelle information.")
    push.dispatch();push.dispatch()
    assert calls==[d.pk]
    assert PushDelivery.objects.get().state=="sent"
    d.expires_at=timezone.now()-timedelta(seconds=1);d.save()
    owner_notice(org,"push:2","subscription","Abonnement","Nouvelle information.")
    push.dispatch()
    assert calls==[d.pk]
    assert not PushDevice.objects.exists()


def test_real_encryption_transport_without_network(settings,monkeypatch):
    import requests
    from types import SimpleNamespace
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
    vapid=ec.generate_private_key(ec.SECP256R1())
    receiver=ec.generate_private_key(ec.SECP256R1())
    settings.WEB_PUSH_PRIVATE_KEY=b64(vapid.private_numbers().private_value.to_bytes(32,"big"))
    settings.WEB_PUSH_PUBLIC_KEY=b64(vapid.public_key().public_bytes(Encoding.X962,PublicFormat.UncompressedPoint))
    settings.WEB_PUSH_SUBJECT="mailto:contact@example.com"
    settings.WEB_PUSH_ENABLED=True
    device=SimpleNamespace(endpoint=PAYLOAD["endpoint"],p256dh=b64(receiver.public_key().public_bytes(Encoding.X962,PublicFormat.UncompressedPoint)),auth=b64(b"x"*16))
    calls=[]
    def fake_request(self,method,url,**kwargs):
        calls.append((method,url,kwargs))
        response=requests.Response()
        response.status_code=201
        response._content=b""
        return response
    monkeypatch.setattr(requests.Session,"request",fake_request)
    assert push.enabled()
    assert push.deliver(device)=="sent"
    assert len(calls)==1
    method,url,kwargs=calls[0]
    assert method.upper()=="POST" and url==device.endpoint
    assert kwargs["allow_redirects"] is False
    assert kwargs["headers"]["content-encoding"]=="aes128gcm"
    assert b"immo-notice" not in kwargs["data"]


def test_logout_revokes_current_push_device(setup,monkeypatch):
    user,org,_,_,_=setup
    monkeypatch.setattr(push_views,"enabled",lambda:True)
    c=session(user)
    assert c.post(PATH,PAYLOAD,format="json").status_code==200
    assert PushDevice.objects.filter(user=user).count()==1
    assert c.post("/api/v1/auth/logout/",{},format="json").status_code==200
    assert not PushDevice.objects.filter(user=user).exists()
