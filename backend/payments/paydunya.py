"""Sandbox-only PayDunya transport. Never accepts a client-provided host."""
import hashlib
import hmac
import json
import re
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit, quote
from urllib.error import URLError
from django.conf import settings
from rest_framework.exceptions import APIException, ValidationError

BASE = "https://app.paydunya.com/sandbox-api/v1/checkout-invoice/"
TOKEN = re.compile(r"test_[A-Za-z0-9_-]{1,150}\Z")

class ProviderUnavailable(APIException):
    status_code = 503
    default_detail = "Service de paiement de test indisponible."

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def enabled():
    return settings.PAYDUNYA_SANDBOX_ENABLED and all((settings.PAYDUNYA_MASTER_KEY,settings.PAYDUNYA_PRIVATE_KEY,settings.PAYDUNYA_TOKEN))

def request_json(path, payload=None):
    if not enabled():
        raise ProviderUnavailable("Le paiement sandbox n’est pas configuré.")
    headers={"Content-Type":"application/json","PAYDUNYA-MASTER-KEY":settings.PAYDUNYA_MASTER_KEY,"PAYDUNYA-PRIVATE-KEY":settings.PAYDUNYA_PRIVATE_KEY,"PAYDUNYA-TOKEN":settings.PAYDUNYA_TOKEN}
    req=Request(BASE+path,data=json.dumps(payload).encode() if payload is not None else None,headers=headers,method="POST" if payload is not None else "GET")
    try:
        with build_opener(NoRedirect()).open(req,timeout=12) as response:
            raw=response.read(262145)
        if len(raw)>262144: raise ValueError()
        data=json.loads(raw)
        if not isinstance(data,dict) or data.get("response_code")!="00": raise ValueError()
        return data
    except (URLError,OSError,ValueError):
        raise ProviderUnavailable() from None

def create_invoice(intent):
    data=request_json("create",{"invoice":{"total_amount":intent.amount_xof,"description":"IMMO MALI PRO - abonnement TEST"},"store":{"name":"BTDIGIT - Sandbox"},"custom_data":{"intent_id":str(intent.pk)}})
    token=data.get("token","")
    url=data.get("response_text","")
    if not isinstance(token,str) or not TOKEN.fullmatch(token) or not isinstance(url,str):
        raise ProviderUnavailable()
    p=urlsplit(url)
    if p.scheme!="https" or p.netloc!="app.paydunya.com" or p.path!="/sandbox-checkout/invoice/"+token or p.query or p.fragment:
        raise ProviderUnavailable()
    return token,url

def confirm_invoice(token,intent):
    if not TOKEN.fullmatch(token): raise ValidationError("Référence sandbox invalide.")
    data=request_json("confirm/"+quote(token,safe=""))
    expected=hashlib.sha512(settings.PAYDUNYA_MASTER_KEY.encode()).hexdigest()
    signature=data.get("hash")
    invoice=data.get("invoice")
    custom=data.get("custom_data")
    if not isinstance(signature,str) or not hmac.compare_digest(signature,expected) or not isinstance(invoice,dict) or not isinstance(custom,dict) or custom.get("intent_id")!=str(intent.pk) or str(invoice.get("total_amount"))!=str(intent.amount_xof):
        raise ProviderUnavailable("La confirmation du prestataire ne correspond pas à la demande.")
    status=data.get("status")
    if status not in ("pending","completed","cancelled","failed"):
        raise ProviderUnavailable()
    return status
