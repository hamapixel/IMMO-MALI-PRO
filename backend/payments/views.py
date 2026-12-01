from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError, NotFound
from django.utils import timezone
from .services import prepare_subscription, prepare_rent
from .models import PaymentIntent

def data(intent):
    state = "expired" if intent.state=="draft" and intent.expires_at<=timezone.now() else intent.state
    return {"id":str(intent.pk),"purpose":intent.purpose,"beneficiary":intent.beneficiary,"amount_xof":intent.amount_xof,"currency":intent.currency,"state":state,"expires_at":intent.expires_at,"checkout_enabled":False}

def positive_id(value):
    if type(value) is not int or not 0<value<2**63:
        raise ValidationError("Identifiant invalide.")
    return value

@never_cache
@api_view(["POST"])
def subscription(request,org_id):
    intent=prepare_subscription(request,org_id,positive_id(request.data.get("plan_id")),request.data.get("billing"),request.data.get("request_key"))
    return Response(data(intent))

@never_cache
@api_view(["POST"])
def rent(request,grant_id):
    intent=prepare_rent(request,grant_id,positive_id(request.data.get("due_id")),request.data.get("request_key"))
    return Response(data(intent))

@never_cache
@api_view(["GET"])
def detail(request,intent_id):
    intent=PaymentIntent.objects.filter(pk=intent_id,payer=request.user,organization__active=True).first()
    if not intent:
        raise NotFound()
    return Response(data(intent))

from . import checkout, paydunya
from rest_framework.decorators import authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from .models import SandboxCheckout
import hashlib
import hmac
from django.conf import settings

def checkout_data(item):
    return {"intent_id":str(item.intent_id),"state":item.state,"checkout_url":item.checkout_url if item.state=="pending" else None,"sandbox":True,"accounting_applied":False}

@never_cache
@api_view(["POST"])
def start_checkout(request,intent_id):
    return Response(checkout_data(checkout.start(request,intent_id)))

@never_cache
@api_view(["POST"])
def refresh_checkout(request,intent_id):
    return Response(checkout_data(checkout.refresh(request,intent_id)))

@never_cache
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def ipn(request):
    if not paydunya.enabled():
        raise NotFound()
    # PayDunya sends form fields using PHP array notation.
    signature=request.data.get("data[hash]","")
    token=request.data.get("data[invoice][token]","")
    expected=hashlib.sha512(settings.PAYDUNYA_MASTER_KEY.encode()).hexdigest()
    if not isinstance(signature,str) or not hmac.compare_digest(signature,expected):
        raise NotFound()
    if not isinstance(token,str) or not paydunya.TOKEN.fullmatch(token):
        raise ValidationError("Référence invalide.")
    item=SandboxCheckout.objects.select_related("intent").filter(token=token).first()
    if not item: raise NotFound()
    # Ignore status and amount from the callback; query the authenticated API.
    checkout.reconcile(item)
    return Response({"received":True})
