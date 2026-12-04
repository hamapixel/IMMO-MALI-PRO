import json
import socket
import ssl
from decimal import Decimal, InvalidOperation
from uuid import UUID
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import APIException

BASE="https://sandbox-api.saspay.me/api/v1/checkout-sessions/"

class ProviderUnavailable(APIException):
    status_code=503
    default_detail="Service SasPay sandbox indisponible."

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def probe_enabled():
    return settings.DEBUG and not settings.SASPAY_LIVE_ENABLED and settings.SASPAY_API_KEY.startswith("sk_test_")

def enabled():
    return probe_enabled() and settings.SASPAY_SANDBOX_ENABLED and settings.SASPAY_SANDBOX_CHECKOUT_CONFIRMED

def unwrap_response(data):
    """Accept the documented bare object or the observed SasPay success envelope."""
    if not isinstance(data, dict):
        raise ValueError("Invalid provider object")
    if any(k in data for k in ("success", "data", "code")):
        if data.get("success") is not True or type(data.get("code")) is not int or not 200 <= data["code"] < 300 or not isinstance(data.get("data"), dict):
            raise ValueError("Invalid provider envelope")
        return data["data"]
    return data


def request_json(path="",payload=None):
    if not enabled():
        raise ProviderUnavailable("SasPay sandbox n’est pas configuré.")
    return _request_json(path,payload)

class ProbeError(Exception):
    """Sanitized diagnostics, never includes provider response or credentials."""


def _request_json(path="",payload=None,diagnostic=False):
    req=Request(BASE+path,data=json.dumps(payload).encode() if payload is not None else None,headers={"Authorization":"Bearer "+settings.SASPAY_API_KEY,"Content-Type":"application/json","Accept":"application/json"},method="POST" if payload is not None else "GET")
    try:
        with build_opener(NoRedirect()).open(req,timeout=12) as response:
            raw=response.read(262145)
        if len(raw)>262144: raise ValueError()
        data=json.loads(raw)
        return unwrap_response(data)
    except (HTTPError, URLError, OSError, ValueError) as exc:
        if diagnostic:
            if isinstance(exc, HTTPError):
                message = f"HTTP {exc.code}"
            else:
                reason = exc.reason if isinstance(exc, URLError) else exc
                if isinstance(reason, socket.gaierror):
                    message = "DNS : résolution du domaine sandbox impossible"
                elif isinstance(reason, ssl.SSLError):
                    message = "TLS : certificat ou négociation HTTPS invalide"
                elif isinstance(reason, TimeoutError):
                    message = "Délai de connexion dépassé"
                elif isinstance(exc, ValueError):
                    message = "Réponse JSON invalide ou trop volumineuse"
                else:
                    message = "Connexion réseau impossible"
            raise ProbeError(message) from None
        raise ProviderUnavailable() from None

def probe():
    """Read-only credential check against the documented sandbox host."""
    if not probe_enabled():
        raise ProviderUnavailable("Utilisez une clé de test en développement, paiement réel désactivé.")
    data=_request_json("?page_size=1",diagnostic=True)
    if type(data.get("count")) is not int or not isinstance(data.get("results"),list):
        raise ProbeError("HTTP réussi, mais format de liste SasPay inattendu")
    # Never return session data, customer details or URLs from the diagnostic.
    return True

def validate(data,intent,token=None):
    try:
        identifier=str(UUID(str(data["id"])))
        if token is not None and identifier!=token: raise ValueError()
        if data["currency"]!="XOF" or Decimal(str(data["amount"]))!=Decimal(intent.amount_xof): raise ValueError()
        if data["metadata"]["intent_id"]!=str(intent.pk): raise ValueError()
        return identifier
    except (KeyError,TypeError,ValueError,InvalidOperation):
        raise ProviderUnavailable("Confirmation SasPay incohérente.") from None

def sandbox_checkout_url(data):
    # The sandbox host is fixed. The provider may use a different route from
    # live checkout; do not invent or rewrite the provider's path.
    url=data.get("checkout_url")
    if not isinstance(url,str) or not url or len(url)>300 or not url.isascii() or any(ord(ch)<=32 or ord(ch)==127 or ch=="\\" for ch in url):
        raise ProviderUnavailable("URL SasPay sandbox invalide.")
    try:
        p=urlsplit(url)
        if p.scheme!="https" or p.netloc!="sandbox-checkout.saspay.me" or not p.path or p.path=="/" or p.query or p.fragment:
            raise ValueError()
    except ValueError:
        raise ProviderUnavailable("URL SasPay sandbox invalide.") from None
    return url


def create_invoice(intent):
    payload={"amount":f"{intent.amount_xof}.00","currency":"XOF","country":"ML","description":"IMMO MALI - Abonnement TEST","metadata":{"intent_id":str(intent.pk)}}
    if not intent.payer.email:
        raise ProviderUnavailable("Une adresse e-mail est nécessaire pour SasPay.")
    payload["customer_email"]=intent.payer.email
    payload["customer_name"]=intent.payer.display_name or intent.organization.name
    payload["expires_at"]=intent.expires_at.isoformat()
    # Server-owned return address, never taken from browser input.
    payload["return_url"]=settings.PUBLIC_APP_URL.rstrip("/") + "/?sandbox_return=" + str(intent.pk)
    data=request_json(payload=payload)
    token=validate(data,intent)
    if data.get("status")!="PENDING":
        raise ProviderUnavailable()
    return token,sandbox_checkout_url(data)

def confirm_invoice(token,intent):
    try:
        token=str(UUID(token))
    except (ValueError,TypeError,AttributeError):
        raise ProviderUnavailable() from None
    current=request_json(token+"/status/")
    data=request_json(token+"/")
    validate(data,intent,token)
    status=data.get("status")
    try:
        if str(UUID(str(current["id"])))!=token or current.get("status")!=status:
            raise ValueError()
        if status=="PAID":
            paid_at=parse_datetime(data["paid_at"])
            if current.get("transaction_status")!="SUCCESS" or UUID(str(current["transaction_id"]))!=UUID(str(data["transaction"])) or not paid_at or timezone.is_naive(paid_at):
                raise ValueError()
            return "completed"
    except (KeyError,TypeError,ValueError):
        raise ProviderUnavailable("Confirmation SasPay incohérente.") from None
    if status in ("CANCELLED","EXPIRED"): return "cancelled"
    if status=="FAILED": return "failed"
    if status=="PENDING": return "pending"
    raise ProviderUnavailable("Statut SasPay non reconnu ou non confirmé.")
