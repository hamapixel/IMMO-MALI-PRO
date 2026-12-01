import base64
import hashlib
import json
import re
from importlib.util import find_spec
from urllib.parse import urlsplit
from django.conf import settings
from django.utils import timezone
from django.db import transaction
from django.db.models import Exists,OuterRef
from .models import PushDevice,PushDelivery

# Only known browser-operated endpoints, never arbitrary user-supplied servers.
HOSTS={"fcm.googleapis.com","updates.push.services.mozilla.com","web.push.apple.com","notify.windows.com"}
def valid_endpoint(value):
    if not isinstance(value,str) or len(value)>1000 or any(ord(c)<33 for c in value) or "\\" in value: return False
    try:
        u=urlsplit(value)
        host=u.hostname
        allowed=host in HOSTS or bool(host and re.fullmatch(r"[a-z0-9-]+\.notify\.windows\.com",host))
        return bool(allowed and u.scheme=="https" and u.netloc==host and u.path.startswith("/") and len(u.path)>1 and not u.fragment and not u.query)
    except ValueError:
        return False

def valid_key(value,length):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]+",value): return False
    try:
        raw=base64.urlsafe_b64decode(value+"="*(-len(value)%4))
        return len(raw)==length and (length!=65 or raw[0]==4) and base64.urlsafe_b64encode(raw).decode().rstrip("=")==value
    except (ValueError,TypeError):
        return False

def enabled():
    return bool(settings.WEB_PUSH_ENABLED and valid_key(settings.WEB_PUSH_PUBLIC_KEY,65) and settings.WEB_PUSH_PRIVATE_KEY and settings.WEB_PUSH_SUBJECT.startswith("mailto:") and find_spec("pywebpush"))

def session_digest(request):
    return hashlib.sha256((request.session.session_key or "").encode()).hexdigest()

def revoke_session(request):
    if request.user.is_authenticated and request.session.session_key:
        PushDevice.objects.filter(user=request.user,session_digest=session_digest(request)).delete()

def deliver(device):
    from pywebpush import webpush,WebPushException
    import requests
    class NoRedirect(requests.Session):
        def request(self,*args,**kwargs):
            kwargs["allow_redirects"]=False
            return super().request(*args,**kwargs)
    if not valid_endpoint(device.endpoint): return "failed"
    try:
        with NoRedirect() as client:
            client.trust_env=False
            response=webpush(subscription_info={"endpoint":device.endpoint,"keys":{"p256dh":device.p256dh,"auth":device.auth}},data=json.dumps({"type":"immo-notice"}),vapid_private_key=settings.WEB_PUSH_PRIVATE_KEY,vapid_claims={"sub":settings.WEB_PUSH_SUBJECT},ttl=300,timeout=8,requests_session=client)
        return "sent" if 200<=response.status_code<300 else "failed"
    except WebPushException as exc:
        if exc.response is not None and exc.response.status_code in (404,410): return "gone"
        return "failed"
    except Exception:
        # Never log endpoint URLs or keys and never blindly retry an ambiguous attempt.
        return "failed"

def dispatch():
    if not enabled(): return
    from .views import authorized
    from datetime import timedelta
    now=timezone.now()
    PushDevice.objects.filter(expires_at__lte=now).delete()
    for device_id in PushDevice.objects.filter(user__is_active=True,expires_at__gt=now).values_list("pk",flat=True).iterator(chunk_size=100):
        # Each delivery is claimed in a committed transaction before outbound I/O.
        device=PushDevice.objects.filter(pk=device_id).select_related("user").first()
        if not device: continue
        already=PushDelivery.objects.filter(device_id=device_id,notification_id=OuterRef("pk"))
        notices=authorized(device.user).filter(read_at__isnull=True,created_at__gte=max(device.created_at,now-timedelta(hours=24))).annotate(attempted=Exists(already)).filter(attempted=False).order_by("created_at","pk")[:10]
        for notice in notices:
            with transaction.atomic():
                current=PushDevice.objects.select_for_update().filter(pk=device_id,user_id=notice.recipient_id,expires_at__gt=timezone.now()).first()
                if not current or not authorized(current.user).filter(pk=notice.pk,read_at__isnull=True).exists(): continue
                attempt,created=PushDelivery.objects.get_or_create(device=current,notification=notice)
            if not created: continue
            with transaction.atomic():
                current=PushDevice.objects.select_for_update().filter(pk=device_id,user_id=notice.recipient_id,expires_at__gt=timezone.now()).first()
                if not current or not authorized(current.user).filter(pk=notice.pk,read_at__isnull=True).exists(): continue
                result=deliver(current)
                if result=="gone":
                    current.delete()
                    break
                PushDelivery.objects.filter(pk=attempt.pk).update(state=result)
