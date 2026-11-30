from unittest.mock import patch
import pytest
from django.db import OperationalError
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

def test_live_public():
    response = APIClient().get("/api/v1/health/live/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "immo-api"}

@pytest.mark.django_db
def test_ready_success():
    with patch("core.views.Redis.from_url") as redis:
        redis.return_value.__enter__.return_value.ping.return_value = True
        response = APIClient().get("/api/v1/health/ready/")
    assert response.status_code == 200

def test_ready_failure_does_not_leak_details():
    with patch("core.views.connection.cursor", side_effect=OperationalError("secret")):
        response = APIClient().get("/api/v1/health/ready/")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}

@pytest.mark.django_db
def test_custom_user_password_is_hashed():
    user = get_user_model().objects.create_user(username="demo", password="a-long-demo-password")
    assert user.password != "a-long-demo-password"
    assert user.check_password("a-long-demo-password")

def test_health_not_writable():
    assert APIClient().post("/api/v1/health/live/").status_code == 405
