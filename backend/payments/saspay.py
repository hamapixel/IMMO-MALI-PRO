import json
from decimal import Decimal, InvalidOperation
from uuid import UUID
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit
from urllib.error import URLError
from django.conf import settings
from rest_framework.exceptions import APIException

BASE="https://sandbox-api.saspay.me/api/v1/checkout-sessions/"

class ProviderUnavailable(APIException):
    status_code=503
    default_detail="Service SasPay sandbox indisponible."

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def enabled():
    return settings.DEBUG and settings.SASPAY_SANDBOX_ENABLED and settings.SASPAY_API_KEY.startswith("sk_test_")

def request_json(path="",payload=None):
    if not enabled():
        raise ProviderUnavailable("SasPay sandbox n’est pas configuré.")
    req=Request(BASE+path,data=json.dumps(payload).encode() if payload is not None else None,headers={"Authorization":"Bearer "+settings.SASPAY_API_KEY,"Content-Type":"application/json","Accept":"application/json"},method="POST" if payload is not None else "GET")
    try:
        with build_opener(NoRedirect()).open(req,timeout=12) as response:
            raw=response.read(262145)
        if len(raw)>262144: raise ValueError()
        data=json.loads(raw)
        if not isinstance(data,dict): raise ValueError()
        return data
    except (URLError,OSError,ValueError):
        raise ProviderUnavailable() from None

def validate(data,intent,token=None):
    try:
        identifier=str(UUID(str(data["id"])))
        if token is not None and identifier!=token: raise ValueError()
        if data["currency"]!="XOF" or Decimal(str(data["amount"]))!=Decimal(intent.amount_xof): raise ValueError()
        if data["metadata"]["intent_id"]!=str(intent.pk): raise ValueError()
        return identifier
    except (KeyError,TypeError,ValueError,InvalidOperation):
        raise ProviderUnavailable("Confirmation SasPay incohérente.") from None

def create_invoice(intent):
    payload={"amount":f"{intent.amount_xof}.00","currency":"XOF","country":"ML","description":"IMMO MALI PRO - Abonnement TEST","metadata":{"intent_id":str(intent.pk)}}
    if intent.payer.email: payload["customer_email"]=intent.payer.email
    data=request_json(payload=payload)
    token=validate(data,intent)
    url=data.get("checkout_url")
    if not isinstance(url,str): raise ProviderUnavailable()
    p=urlsplit(url)
    if p.scheme!="https" or p.netloc!="pay.saspay.me" or not p.path.startswith("/checkout/") or p.query or p.fragment or data.get("status")!="PENDING":
        raise ProviderUnavailable()
    return token,url

def confirm_invoice(token,intent):
    try:
        token=str(UUID(token))
    except (ValueError,TypeError,AttributeError):
        raise ProviderUnavailable() from None
    data=request_json(token+"/")
    validate(data,intent,token)
    status=data.get("status")
    if status=="PAID" and data.get("transaction") and data.get("paid_at"):
        return "completed"
    if status in ("CANCELLED","EXPIRED"): return "cancelled"
    if status=="FAILED": return "failed"
    if status=="PENDING": return "pending"
    raise ProviderUnavailable("Statut SasPay non reconnu ou non confirmé.")
