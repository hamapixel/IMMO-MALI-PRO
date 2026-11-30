import hashlib
from django.conf import settings
from django.contrib.auth import logout
from redis import Redis
from redis.exceptions import RedisError
from rest_framework.permissions import BasePermission


class IsFullyAuthenticated(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user.is_authenticated and user.is_active and (
            not user.requires_mfa or request.session.get("mfa_verified") is True
        ))


def rate_allowed(request, scope, identity="", limit=8, window=300):
    # REMOTE_ADDR only: do not trust arbitrary X-Forwarded-For.
    # The reverse proxy must also limit traffic in production.
    ip = request.META.get("REMOTE_ADDR", "unknown")
    keys = ["auth:rate:" + scope + ":ip:" + hashlib.sha256(ip.encode()).hexdigest()]
    if identity:
        keys.append("auth:rate:" + scope + ":id:" + hashlib.sha256(identity.encode()).hexdigest())
    script = "local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],ARGV[1]); end; return n"
    try:
        with Redis.from_url(settings.REDIS_URL, socket_timeout=2, socket_connect_timeout=2) as redis:
            counts = [redis.eval(script, 1, key, window) for key in keys]
        return counts[0] <= limit * 5 and (len(counts) == 1 or counts[1] <= limit)
    except RedisError:
        return False


def clear_session(request):
    logout(request)
