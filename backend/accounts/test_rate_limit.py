"""P19E regression checks against the isolated development/CI Redis service."""
import hashlib
import uuid
from unittest.mock import patch

import pytest
from django.conf import settings
from django.test import RequestFactory
from redis import Redis
from redis.exceptions import ConnectionError

from .security import rate_allowed


@pytest.fixture
def rate_scope():
    scope = "p19e-test-" + uuid.uuid4().hex
    with Redis.from_url(settings.REDIS_URL, socket_timeout=2, socket_connect_timeout=2) as redis:
        try:
            yield scope, redis
        finally:
            for key in redis.scan_iter(match="auth:rate:" + scope + ":*"):
                redis.delete(key)


def req(ip="192.0.2.1", **headers):
    return RequestFactory().post("/", REMOTE_ADDR=ip, **headers)


def key(scope, kind, value):
    return "auth:rate:" + scope + ":" + kind + ":" + hashlib.sha256(value.encode()).hexdigest()


def test_identity_limit_shared_across_addresses(rate_scope):
    scope, redis = rate_scope
    assert rate_allowed(req(), scope, "same", limit=2, window=60)
    assert rate_allowed(req("192.0.2.2"), scope, "same", limit=2, window=60)
    assert not rate_allowed(req("192.0.2.3"), scope, "same", limit=2, window=60)
    identity_key = key(scope, "id", "same")
    assert redis.get(identity_key) == b"2"
    assert 0 < redis.ttl(identity_key) <= 60
    assert rate_allowed(req("192.0.2.3"), scope, "other", limit=2, window=60)


def test_blocked_ip_cannot_allocate_identity_keys_or_spoof_forwarding(rate_scope):
    scope, redis = rate_scope
    for n in range(5):
        assert rate_allowed(req(), scope, f"account-{n}", limit=1, window=60)
    assert not rate_allowed(req(HTTP_X_FORWARDED_FOR="192.0.2.9"), scope, "new", limit=1, window=60)
    assert not redis.exists(key(scope, "id", "new"))
    ip_key = key(scope, "ip", "192.0.2.1")
    assert redis.get(ip_key) == b"5"
    assert 0 < redis.ttl(ip_key) <= 60
    assert rate_allowed(req("192.0.2.9"), scope, "new", limit=1, window=60)


def test_rate_limit_without_identity_and_missing_ttl(rate_scope):
    scope, redis = rate_scope
    ip_key = key(scope, "ip", "192.0.2.1")
    redis.set(ip_key, 5)
    assert not rate_allowed(req(), scope, limit=1, window=60)
    assert 0 < redis.ttl(ip_key) <= 60
    redis.delete(ip_key)
    assert rate_allowed(req(), scope, limit=1, window=60)
    assert redis.get(ip_key) == b"1"


def test_rate_limit_fails_closed_when_redis_unavailable():
    with patch("accounts.security.Redis.from_url", side_effect=ConnectionError("unavailable")):
        assert not rate_allowed(req(), "login", "account")
