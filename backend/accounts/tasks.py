from celery import shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from urllib.parse import urlencode


@shared_task(ignore_result=True)
def send_reset_link(email):
    if not email:
        return
    user = get_user_model().objects.filter(email__iexact=email, is_active=True).first()
    if not user or not user.has_usable_password():
        return
    query = urlencode({"uid": urlsafe_base64_encode(force_bytes(user.pk)), "token": default_token_generator.make_token(user)})
    url = settings.PUBLIC_APP_URL.rstrip("/") + "/#reset?" + query
    send_mail("Réinitialisation — IMMO MALI PRO", "Pour modifier votre mot de passe, ouvrez ce lien (30 minutes) :\n" + url + "\nSi vous n'êtes pas à l'origine de cette demande, ignorez ce message.", settings.DEFAULT_FROM_EMAIL, [user.email])
