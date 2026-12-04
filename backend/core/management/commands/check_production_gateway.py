"""Smoke-test the production HTTP gateway from inside the isolated stack.

The forwarded HTTPS header models a trusted ingress; this does not test TLS.
Never run this command against a customer's public service.
"""
import json
from http.client import HTTPConnection
from urllib.parse import urlsplit
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Check private Nginx-to-Django routing, HTTPS redirect and CSRF cookie."

    def handle(self, *args, **options):
        if settings.DEBUG or settings.SASPAY_LIVE_ENABLED or settings.WEB_PUSH_ENABLED:
            raise CommandError("Use the isolated production smoke configuration.")
        host = urlsplit(settings.PUBLIC_APP_URL).netloc

        def get(path, secure=True, domain=host):
            conn = HTTPConnection("frontend", 80, timeout=10)
            try:
                conn.request("GET", path, headers={
                    "Host": domain, "X-Forwarded-Proto": "https" if secure else "http",
                })
                response = conn.getresponse()
                return response.status, response.getheaders(), response.read()
            finally:
                conn.close()

        def require(condition, label):
            if not condition:
                raise CommandError("Gateway check failed: " + label)
            self.stdout.write(self.style.SUCCESS(label))

        status, headers, body = get("/")
        require(status == 200 and b"<html" in body.lower(), "Frontend HTML OK")
        status, headers, body = get("/manifest.webmanifest")
        require(status == 200 and bool(json.loads(body).get("name")), "PWA manifest OK")
        status, headers, body = get("/api/v1/health/ready/")
        require(status == 200 and json.loads(body).get("status") == "ok", "Nginx -> Django -> PostgreSQL/Redis OK")
        status, headers, body = get("/api/v1/health/ready/", secure=False)
        location = dict((k.lower(), v) for k, v in headers).get("location", "")
        require(status in (301, 308) and location == settings.PUBLIC_APP_URL.rstrip("/") + "/api/v1/health/ready/", "API HTTP-to-HTTPS redirect OK")
        status, headers, body = get("/api/v1/auth/csrf/")
        cookies = [v.lower() for k, v in headers if k.lower() == "set-cookie"]
        require(status == 200 and bool(json.loads(body).get("csrfToken")), "CSRF endpoint OK")
        require(any(c.startswith(settings.CSRF_COOKIE_NAME.lower() + "=") and "; secure" in c and "; httponly" in c and "samesite=lax" in c for c in cookies), "Secure HttpOnly SameSite CSRF cookie OK")
        status, _, _ = get("/api/v1/health/ready/", domain="untrusted.example.invalid")
        require(status == 400, "Untrusted Host rejected")
        self.stdout.write(self.style.SUCCESS("Production gateway smoke test passed (simulated HTTPS ingress)."))
