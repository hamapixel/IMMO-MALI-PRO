from types import SimpleNamespace
from unittest.mock import patch
import uuid

from django.test import RequestFactory
from redis.exceptions import RedisError
from .security import IsFullyAuthenticated, rate_allowed


def test_permission_requires_verified_mfa_for_professionals():
    permission = IsFullyAuthenticated()
    user = SimpleNamespace(is_authenticated=True, is_active=True, requires_mfa=True)
    request = SimpleNamespace(user=user, session={})
    assert not permission.has_permission(request, None)
    request.session["mfa_verified"] = True
    assert permission.has_permission(request, None)
    user.is_active = False
    assert not permission.has_permission(request, None)


def test_redis_rate_limit_blocks_repeated_attempts():
    request = RequestFactory().post("/", REMOTE_ADDR="127.0.0.1")
    scope = "test-" + uuid.uuid4().hex
    assert rate_allowed(request, scope, "account", limit=2, window=10)
    assert rate_allowed(request, scope, "account", limit=2, window=10)
    assert not rate_allowed(request, scope, "account", limit=2, window=10)


def test_redis_failure_fails_closed():
    request = RequestFactory().post("/")
    with patch("accounts.security.Redis.from_url", side_effect=RedisError("unavailable")):
        assert not rate_allowed(request, "test", "account")
