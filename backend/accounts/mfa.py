import base64
import hashlib
import hmac
import secrets
import time
from io import BytesIO

import pyotp
import qrcode
from qrcode.image.svg import SvgPathImage
from django.conf import settings
from django.contrib.auth.hashers import make_password, check_password


def secret_for(user):
    # Per-account secret derived from a separate server key and random seed.
    # A database dump alone does not disclose the authenticator secret.
    raw = hmac.new(settings.MFA_MASTER_KEY.encode(), f"immo-totp-v1:{user.pk}:{user.mfa_seed}".encode(), hashlib.sha256).digest()[:20]
    return base64.b32encode(raw).decode("ascii")


def setup_payload(user):
    secret = secret_for(user)
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.phone or user.email or user.username, issuer_name="IMMO MALI PRO")
    image = qrcode.make(uri, image_factory=SvgPathImage)
    buffer = BytesIO()
    image.save(buffer)
    return {"secret": secret, "qr": "data:image/svg+xml;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")}


def match_counter(user, code, now=None):
    if not isinstance(code, str) or len(code) != 6 or not code.isascii() or not code.isdigit():
        return None
    current = int(time.time() if now is None else now) // 30
    totp = pyotp.TOTP(secret_for(user))
    for counter in (current, current - 1, current + 1):
        if counter > user.mfa_last_counter and hmac.compare_digest(totp.generate_otp(counter), code):
            return counter
    return None


def new_recovery_codes():
    codes = [secrets.token_hex(8).upper() for _ in range(8)]
    return codes, [make_password(code) for code in codes]


def consume_recovery(user, code):
    if not isinstance(code, str):
        return False
    code = code.strip().upper()
    if len(code) != 16:
        return False
    for index, encoded in enumerate(user.recovery_hashes):
        if check_password(code, encoded):
            user.recovery_hashes.pop(index)
            return True
    return False
