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
    return {"intent_id":str(item.intent_id),"organization_id":str(item.intent.organization_id),"amount_xof":item.intent.amount_xof,"state":item.state,"checkout_url":item.checkout_url if item.state=="pending" else None,"sandbox":True,"accounting_applied":False}

@never_cache
@api_view(["POST"])
def start_checkout(request,intent_id):
    return Response(checkout_data(checkout.start(request,intent_id)))

@never_cache
@api_view(["POST"])
def refresh_checkout(request,intent_id):
    return Response(checkout_data(checkout.refresh(request,intent_id)))

from organizations.models import Organization
from django.core.paginator import Paginator

@never_cache
@api_view(["GET"])
def history(request,org_id):
    if not Organization.objects.filter(pk=org_id,founder=request.user,active=True).exists():
        raise NotFound()
    qs=PaymentIntent.objects.filter(organization_id=org_id,payer=request.user,purpose="subscription",beneficiary="platform").select_related("sandbox_checkout").order_by("-created_at","-pk")
    page=Paginator(qs,10).get_page(request.query_params.get("page",1))
    items=[]
    for intent in page:
        item=data(intent)
        session=getattr(intent,"sandbox_checkout",None)
        plan_id,billing=intent.target.split(":",1)
        item.update(plan_id=int(plan_id),billing=billing,created_at=intent.created_at,checkout=checkout_data(session) if session else None)
        items.append(item)
    return Response({"items":items,"page":page.number,"pages":page.paginator.num_pages,"count":page.paginator.count,"sandbox_enabled":saspay.enabled()})


from . import live
from .models import LiveSubscriptionCheckout
from accounts.security import rate_allowed

@never_cache
@api_view(["POST"])
def live_start(request, org_id):
    if not rate_allowed(request, "live-start", str(request.user.pk), limit=10, window=300):
        return Response({"detail": "Trop de tentatives."}, status=429)
    return Response(live.data(live.create(request, org_id, positive_id(request.data.get("plan_id")), request.data.get("billing"), request.data.get("request_key"))))

@never_cache
@api_view(["POST"])
def live_refresh(request, payment_id):
    p = live.owned(request, payment_id)
    if p.state == "pending" and not rate_allowed(request, "live-refresh", str(request.user.pk), limit=30, window=60):
        return Response({"detail": "Vérification momentanément limitée."}, status=429)
    return Response(live.data(live.reconcile(p)))

@never_cache
@api_view(["GET"])
def live_history(request, org_id):
    if not Organization.objects.filter(pk=org_id, founder=request.user, active=True).exists():
        raise NotFound()
    qs = LiveSubscriptionCheckout.objects.filter(organization_id=org_id, payer=request.user).select_related("plan").order_by("-created_at")
    page = Paginator(qs, 10).get_page(request.query_params.get("page", 1))
    return Response({"enabled": live.configured(), "items": [live.data(p) for p in page], "page": page.number, "pages": page.paginator.num_pages, "count": page.paginator.count})
