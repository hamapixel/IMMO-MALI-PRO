import json
import re
import secrets
import time
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, login, logout, get_user_model, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from .mfa import setup_payload, match_counter, new_recovery_codes, consume_recovery
from .security import rate_allowed
from .tasks import send_reset_link

User = get_user_model()


def reply(data, status=200):
    return JsonResponse(data, status=status)


def error(message, status=400):
    return reply({"detail": message}, status)


def body(request):
    try:
        if len(request.body) > 16384:
            return {}
        value = json.loads(request.body)
        return value if isinstance(value, dict) else {}
    except (ValueError, UnicodeError):
        return {}


def text(data, key, max_length=254):
    value = data.get(key, "")
    return value if isinstance(value, str) and len(value) <= max_length else ""


def phone_number(value):
    value = re.sub(r"[\s-]", "", value)
    if re.fullmatch(r"[0-9]{8}", value):
        value = "+223" + value
    if re.fullmatch(r"\+223[0-9]{8}", value):
        return value
    if re.fullmatch(r"\+(?!223)[1-9][0-9]{7,14}", value):
        return value
    return ""


def public_user(user):
    return {"id": user.pk, "name": user.display_name or user.get_full_name() or (user.username if user.is_superuser else "Compte"), "account_type": "superadmin" if user.is_superuser else user.account_type, "mfa_enabled": user.mfa_enabled}


def pending_user(request):
    pending = request.session.get("pending_auth")
    if not isinstance(pending, dict) or time.time() >= pending.get("expires", 0):
        return None
    user = User.objects.filter(pk=pending.get("uid"), is_active=True).first()
    if not user or not constant_time_compare(pending.get("auth_hash", ""), user.get_session_auth_hash()):
        return None
    return user


def challenge(user):
    if user.mfa_enabled:
        return {"state": "mfa"}
    return {"state": "enroll", **setup_payload(user)}


def finish(request, user, verified=False):
    request.session.pop("pending_auth", None)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session["mfa_verified"] = verified
    # A bounded, persistent session: ordinary workspaces survive several workdays.
    # An absolute expiry prevents background requests from silently extending it.
    duration = settings.PLATFORM_SESSION_AGE if user.is_superuser or user.is_staff else settings.WORKSPACE_SESSION_AGE
    request.session.set_expiry(timezone.now() + timedelta(seconds=duration))
    return {"state": "authenticated", "user": public_user(user)}


@never_cache
@require_GET
def csrf(request):
    return reply({"csrfToken": get_token(request)})


@never_cache
@require_GET
def session_status(request):
    if request.user.is_authenticated:
        if request.user.requires_mfa and request.session.get("mfa_verified") is not True:
            logout(request)
        else:
            return reply({"state": "authenticated", "user": public_user(request.user)})
    user = pending_user(request)
    return reply(challenge(user) if user else {"state": "anonymous"})


@never_cache
@require_POST
@csrf_protect
def register(request):
    data = body(request)
    if not rate_allowed(request, "register", limit=4, window=600):
        return error("Trop de tentatives. Réessayez plus tard.", 429)
    name = text(data, "name", 150).strip()
    phone = phone_number(text(data, "phone", 40))
    email = text(data, "email").strip().lower()
    kind = text(data, "account_type", 12)
    password = text(data, "password", 128)
    if not name or not phone or kind not in {"agency", "owner", "client"}:
        return error("Vérifiez le nom, le téléphone et le type de compte.")
    if kind != "client" and not email:
        return error("Une adresse e-mail est nécessaire pour le compte professionnel.")
    if email:
        try:
            validate_email(email)
        except ValidationError:
            return error("Adresse e-mail invalide.")
    user = User(username=uuid.uuid4().hex, display_name=name, phone=phone, email=email, account_type=kind)
    try:
        validate_password(password, user)
    except ValidationError as exc:
        return error(" ".join(exc.messages))
    user.set_password(password)
    try:
        with transaction.atomic():
            user.save()
            from organizations.services import provision_organization
            provision_organization(user)
    except IntegrityError:
        return error("Impossible de créer ce compte. Utilisez la récupération si vous êtes déjà inscrit.", 409)
    # No login until the password flow (and MFA where required) completes.
    return reply({"state": "registered"}, 201)


@never_cache
@require_POST
@csrf_protect
def sign_in(request):
    data = body(request)
    identity = text(data, "identity").strip().lower()
    password = text(data, "password", 128)
    phone = phone_number(identity)
    key = phone or identity
    if not rate_allowed(request, "login", key, limit=8):
        return error("Trop de tentatives. Réessayez plus tard.", 429)
    candidate = None
    if phone:
        candidate = User.objects.filter(phone=phone).first()
    elif "@" in identity:
        candidate = User.objects.filter(email__iexact=identity).first()
    elif identity:
        candidate = User.objects.filter(username__iexact=identity, is_superuser=True).first()
    user = authenticate(request, username=candidate.username if candidate else "missing-" + uuid.uuid4().hex, password=password)
    if not user or not user.is_active:
        return error("Identifiant ou mot de passe incorrect.", 401)
    from notifications.push import revoke_session
    revoke_session(request)
    logout(request)
    if not user.requires_mfa:
        return reply(finish(request, user))
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user.pk)
        if not user.mfa_seed:
            user.mfa_seed = secrets.token_hex(32)
            user.save(update_fields=["mfa_seed"])
    request.session.cycle_key()
    request.session["pending_auth"] = {"uid": user.pk, "expires": time.time() + 300, "auth_hash": user.get_session_auth_hash()}
    request.session.set_expiry(300)
    return reply(challenge(user))


@never_cache
@require_POST
@csrf_protect
def verify_mfa(request):
    user = pending_user(request)
    if not user:
        return error("La vérification a expiré. Reconnectez-vous.", 401)
    if not rate_allowed(request, "mfa", str(user.pk), limit=8):
        logout(request)
        return error("Trop de tentatives. Reconnectez-vous plus tard.", 429)
    data = body(request)
    code = text(data, "code", 32).strip()
    recovery = data.get("recovery") is True
    codes = None
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user.pk)
        if not user.is_active or not constant_time_compare(request.session["pending_auth"]["auth_hash"], user.get_session_auth_hash()):
            logout(request)
            return error("La vérification a expiré.", 401)
        if recovery:
            if not user.mfa_enabled or not consume_recovery(user, code):
                return error("Code incorrect ou déjà utilisé.", 401)
            user.save(update_fields=["recovery_hashes"])
        else:
            counter = match_counter(user, code)
            if counter is None:
                return error("Code incorrect ou déjà utilisé.", 401)
            user.mfa_last_counter = counter
            if not user.mfa_enabled:
                codes, user.recovery_hashes = new_recovery_codes()
                user.mfa_enabled = True
            user.save(update_fields=["mfa_last_counter", "mfa_enabled", "recovery_hashes"])
    result = finish(request, user, verified=True)
    if codes:
        result["recovery_codes"] = codes
    return reply(result)


@never_cache
@require_POST
@csrf_protect
def sign_out(request):
    from notifications.push import revoke_session
    revoke_session(request)
    logout(request)
    return reply({"state": "anonymous"})


@never_cache
@require_POST
@csrf_protect
def reset_request(request):
    email = text(body(request), "email").strip().lower()
    if not rate_allowed(request, "reset", email, limit=4, window=900):
        return error("Trop de tentatives. Réessayez plus tard.", 429)
    # Enqueue the same job regardless of whether the account exists.
    try:
        send_reset_link.delay(email)
    except Exception:
        return error("Service momentanément indisponible.", 503)
    return reply({"detail": "Si un compte correspond, un lien sera envoyé à cette adresse."})


@never_cache
@require_POST
@csrf_protect
def reset_confirm(request):
    data = body(request)
    uid = text(data, "uid", 80)
    if not rate_allowed(request, "reset-confirm", uid, limit=8):
        return error("Trop de tentatives. Réessayez plus tard.", 429)
    try:
        pk = int(force_str(urlsafe_base64_decode(uid)))
        if pk <= 0 or pk > 9223372036854775807:
            raise ValueError()
    except (ValueError, TypeError, OverflowError, UnicodeError):
        return error("Lien invalide ou expiré.")
    with transaction.atomic():
        user = User.objects.select_for_update().filter(pk=pk, is_active=True).first()
        if not user or not default_token_generator.check_token(user, text(data, "token", 128)):
            return error("Lien invalide ou expiré.")
        password = text(data, "password", 128)
        try:
            validate_password(password, user)
        except ValidationError as exc:
            return error(" ".join(exc.messages))
        user.set_password(password)
        user.save(update_fields=["password"])
        from notifications.models import PushDevice
        PushDevice.objects.filter(user=user).delete()
    logout(request)
    return reply({"detail": "Mot de passe modifié. Reconnectez-vous."})


@never_cache
@require_POST
@csrf_protect
def change_password(request):
    if not request.user.is_authenticated or not request.user.is_active or (request.user.requires_mfa and request.session.get("mfa_verified") is not True):
        return error("Reconnectez-vous pour modifier votre mot de passe.", 403)
    if not rate_allowed(request, "password-change", str(request.user.pk), limit=5, window=900):
        return error("Trop de tentatives. Réessayez plus tard.", 429)
    data = body(request)
    current = text(data, "current_password", 128)
    password = text(data, "new_password", 128)
    if not password or password != text(data, "confirmation", 128):
        return error("Les nouveaux mots de passe doivent correspondre.")
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=request.user.pk)
        if not user.is_active or not constant_time_compare(user.get_session_auth_hash(), request.user.get_session_auth_hash()) or not user.check_password(current):
            return error("Mot de passe actuel incorrect.")
        if user.check_password(password):
            return error("Choisissez un nouveau mot de passe différent.")
        try:
            validate_password(password, user)
        except ValidationError as exc:
            return error(" ".join(exc.messages))
        user.set_password(password)
        user.save(update_fields=["password"])
        from notifications.models import PushDevice
        PushDevice.objects.filter(user=user).delete()
    # Rotate this authenticated session, preserving MFA and its absolute expiry.
    # Other sessions fail Django's password-hash verification.
    update_session_auth_hash(request, user)
    return reply({"detail": "Mot de passe modifié. Les autres sessions ne sont plus valides."})
