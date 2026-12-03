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


# Atomic fixed windows. An exhausted IP cannot keep allocating new identity
# keys; rejected attempts do not extend the window or grow counters.
_RATE_SCRIPT = """
local function blocked(key, limit)
    local value = redis.call('GET', key)
    if value and redis.call('TTL', key) < 0 then
        redis.call('EXPIRE', key, ARGV[3])
    end
    return value and tonumber(value) >= limit
end
local function consume(key)
    local count = redis.call('INCR', key)
    if count == 1 then redis.call('EXPIRE', key, ARGV[3]) end
end
if blocked(KEYS[1], tonumber(ARGV[1])) then return 0 end
consume(KEYS[1])
if #KEYS == 2 then
    if blocked(KEYS[2], tonumber(ARGV[2])) then return 0 end
    consume(KEYS[2])
end
return 1
"""


def rate_allowed(request, scope, identity="", limit=8, window=300):
    # Only the socket peer is trusted. A reverse proxy must enforce its own
    # per-client limits; never accept a caller-supplied forwarding header.
    ip = request.META.get("REMOTE_ADDR", "unknown")
    keys = ["auth:rate:" + scope + ":ip:" + hashlib.sha256(ip.encode()).hexdigest()]
    if identity:
        keys.append("auth:rate:" + scope + ":id:" + hashlib.sha256(identity.encode()).hexdigest())
    try:
        with Redis.from_url(settings.REDIS_URL, socket_timeout=2, socket_connect_timeout=2) as redis:
            return redis.eval(_RATE_SCRIPT, len(keys), *keys, limit * 5, limit, window) == 1
    except RedisError:
        return False


def clear_session(request):
    logout(request)
