from django.conf import settings
from django.db import connection, DatabaseError
from redis import Redis
from redis.exceptions import RedisError
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def live(request):
    return Response({"status": "ok", "service": "immo-api"})

@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def ready(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        with Redis.from_url(settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1) as client:
            if not client.ping():
                return Response({"status": "unavailable"}, status=503)
    except (DatabaseError, RedisError):
        return Response({"status": "unavailable"}, status=503)
    return Response({"status": "ok", "service": "immo-api"})
