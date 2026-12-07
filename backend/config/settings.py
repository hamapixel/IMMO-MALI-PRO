import os
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY or (not DEBUG and (SECRET_KEY.startswith("dev-only") or len(SECRET_KEY) < 50)):
    raise ImproperlyConfigured("Set a secure DJANGO_SECRET_KEY.")
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "backend"] if DEBUG else [
    x.strip() for x in os.getenv("DJANGO_ALLOWED_HOSTS", "").split(",") if x.strip()
]
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "rest_framework", "accounts", "core", "organizations", "platformops", "properties", "clients", "leases", "rentals", "cashbook", "payouts", "land", "sales", "operations", "clientportal", "marketplace.apps.MarketplaceConfig", "payments", "notifications",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": os.getenv("POSTGRES_DB", "immo_mali"),
    "USER": os.getenv("POSTGRES_USER", "immo"),
    "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
    "HOST": os.getenv("POSTGRES_HOST", "db"),
    "PORT": 5432,
    "OPTIONS": {"connect_timeout": 3},
}}
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "fr"
TIME_ZONE = "Africa/Bamako"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["accounts.security.IsFullyAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
# Cookies are scoped to a hostname, NOT a TCP port. Other Django apps on
# localhost must never overwrite IMMO's authentication or CSRF cookies.
SESSION_COOKIE_NAME = "immo_mali_sessionid"
CSRF_COOKIE_NAME = "immo_mali_csrftoken"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_SSL_REDIRECT = not DEBUG
# Enable only behind the private production gateway and a trusted HTTPS ingress.
if not DEBUG and os.getenv("DJANGO_TRUST_PROXY", "0") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 0 if DEBUG else int(os.getenv("DJANGO_HSTS_SECONDS", "3600"))
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"


# Authentication / P02
MFA_MASTER_KEY = os.getenv("MFA_MASTER_KEY", SECRET_KEY if DEBUG else "")
if not DEBUG and (len(MFA_MASTER_KEY) < 50 or MFA_MASTER_KEY == SECRET_KEY):
    raise ImproperlyConfigured("Set a distinct, durable MFA_MASTER_KEY.")
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 12 * 60 * 60
# Fully authenticated workspace accounts have a fixed seven-day lifetime.
WORKSPACE_SESSION_AGE = 7 * 24 * 60 * 60
PLATFORM_SESSION_AGE = 12 * 60 * 60
PASSWORD_RESET_TIMEOUT = 1800
DATA_UPLOAD_MAX_MEMORY_SIZE = 16384
PUBLIC_APP_URL = os.getenv("PUBLIC_APP_URL", "http://localhost:8040" if DEBUG else "")
if not DEBUG and not PUBLIC_APP_URL.startswith("https://"):
    raise ImproperlyConfigured("Set PUBLIC_APP_URL to the HTTPS application origin.")
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend" if DEBUG else "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = os.getenv("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "1") == "1"
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "noreply@example.invalid")

# P05 uploads: temporary files; document API enforces its own size/count limits.
FILE_UPLOAD_MAX_MEMORY_SIZE = 0
# Branding needs one logo and one banner in an atomic request.
# The individual upload endpoints retain their own file-size and count checks.
DATA_UPLOAD_MAX_NUMBER_FILES = 2

# P09: one scheduler process, hourly catch-up with organization locks.
CELERY_BEAT_SCHEDULE = {"rent-monthly-catchup": {"task": "rentals.tasks.generate_monthly", "schedule": 3600.0}}

# P18B: SasPay sandbox only, disabled by default.
SASPAY_SANDBOX_ENABLED = os.getenv("SASPAY_SANDBOX_ENABLED","0") == "1" and DEBUG
SASPAY_API_KEY = os.getenv("SASPAY_API_KEY","")
# Hosted sandbox uses a shared checkout domain: only enable after provider confirms test instruments.
SASPAY_SANDBOX_CHECKOUT_CONFIRMED = os.getenv("SASPAY_SANDBOX_CHECKOUT_CONFIRMED","0") == "1"

# P18E: hourly catch-up, deduplicated reminder stages in Bamako time.
CELERY_BEAT_SCHEDULE["notification-reminders"] = {"task":"notifications.tasks.send_reminders","schedule":3600.0}

# P18E Web Push is disabled until keys and transport are configured.
WEB_PUSH_ENABLED = os.getenv("WEB_PUSH_ENABLED","0")=="1"
WEB_PUSH_PUBLIC_KEY = os.getenv("WEB_PUSH_PUBLIC_KEY","")
WEB_PUSH_PRIVATE_KEY = os.getenv("WEB_PUSH_PRIVATE_KEY","")
WEB_PUSH_SUBJECT = os.getenv("WEB_PUSH_SUBJECT","")
CELERY_BEAT_SCHEDULE["notification-push"]={"task":"notifications.tasks.dispatch_push","schedule":60.0}

# Live checkout is never enabled in DEBUG, and requires explicit merchant settings.
SASPAY_LIVE_ENABLED = os.getenv("SASPAY_LIVE_ENABLED", "0") == "1"
SASPAY_LIVE_KEY = os.getenv("SASPAY_LIVE_KEY", "")
SASPAY_MERCHANT_ID = os.getenv("SASPAY_MERCHANT_ID", "")
SASPAY_PUBLIC_ORIGIN = os.getenv("SASPAY_PUBLIC_ORIGIN", "")
CELERY_BEAT_SCHEDULE["saspay-live-reconcile"] = {"task": "payments.tasks.reconcile_live", "schedule": 60.0}
