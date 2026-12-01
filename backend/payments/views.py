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
