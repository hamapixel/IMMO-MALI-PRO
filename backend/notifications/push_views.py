from django.db import transaction
from django.utils import timezone
from django.conf import settings
from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from .models import PushDevice
from .push import enabled,valid_endpoint,valid_key,session_digest

@never_cache
@api_view(["GET","POST","DELETE"])
def device(request):
    digest=session_digest(request)
    scope=PushDevice.objects.filter(user=request.user,session_digest=digest)
    if request.method=="GET":
        return Response({"enabled":enabled(),"public_key":settings.WEB_PUSH_PUBLIC_KEY if enabled() else None,"registered":scope.filter(expires_at__gt=timezone.now()).exists()})
    if request.method=="DELETE":
        scope.delete()
        return Response({"registered":False})
    if not enabled(): raise ValidationError("Web Push indisponible.")
    if not request.session.session_key: raise ValidationError("Session indisponible.")
    payload=request.data
    if not isinstance(payload,dict): raise ValidationError("Abonnement invalide.")
    endpoint=payload.get("endpoint")
    keys=payload.get("keys")
    if not valid_endpoint(endpoint) or not isinstance(keys,dict) or not valid_key(keys.get("p256dh"),65) or not valid_key(keys.get("auth"),16):
        raise ValidationError("Abonnement navigateur non pris en charge.")
    with transaction.atomic():
        from django.contrib.auth import get_user_model
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        existing=PushDevice.objects.select_for_update().filter(endpoint=endpoint).first()
        if existing and existing.user_id!=request.user.pk:
            raise ValidationError("Cet appareil est déjà associé à un autre compte. Désactivez les notifications sur cet appareil.")
        if not existing and PushDevice.objects.filter(user=request.user,expires_at__gt=timezone.now()).count()>=10:
            raise ValidationError("Limite de dix appareils atteinte.")
        scope.exclude(endpoint=endpoint).delete()
        PushDevice.objects.update_or_create(endpoint=endpoint,defaults={"user":request.user,"session_digest":digest,"p256dh":keys["p256dh"],"auth":keys["auth"],"expires_at":request.session.get_expiry_date()})
    return Response({"registered":True})
