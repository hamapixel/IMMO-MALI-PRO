from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError, NotFound
from django.utils import timezone
from .services import prepare_subscription
from .models import PaymentIntent
from . import saspay

def data(intent):
    state = "expired" if intent.state=="draft" and intent.expires_at<=timezone.now() else intent.state
    return {"id":str(intent.pk),"purpose":intent.purpose,"beneficiary":intent.beneficiary,"amount_xof":intent.amount_xof,"currency":intent.currency,"state":state,"expires_at":intent.expires_at,"checkout_enabled":intent.purpose=="subscription" and saspay.enabled()}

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
@api_view(["GET"])
def detail(request,intent_id):
    intent=PaymentIntent.objects.filter(pk=intent_id,payer=request.user,organization__active=True,organization__founder=request.user,purpose="subscription",beneficiary="platform").first()
    if not intent:
        raise NotFound()
    return Response(data(intent))

from . import checkout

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
