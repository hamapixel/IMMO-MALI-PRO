from django.db.models import Q
from django.core.paginator import Paginator
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.exceptions import NotFound
from .models import Notification

def authorized(user):
    # Recheck current access on every request, including old notifications.
    return Notification.objects.filter(recipient=user,organization__active=True).filter(
        Q(grant__isnull=True,organization__founder=user)|
        Q(grant__state="active",grant__user=user,grant__client__active=True,grant__client__organization_id=models_org())
    ).filter(Q(grant__isnull=True)|Q(category="account",event_key__startswith="portal:")|Q(category="account",event_key__startswith="lease-reminder:",grant__client__is_tenant=True)|Q(category="payment",event_key__startswith="sale-reminder:",grant__client__is_buyer=True)|(Q(category="payment",grant__client__is_tenant=True)&~Q(event_key__startswith="sale-reminder:")))
def inbox(request):
    return authorized(request.user)

def models_org():
    from django.db.models import F
    return F("organization_id")

def row(n):
    return {"id":n.pk,"category":n.category,"title":n.title,"message":n.message,"organization":n.organization.name,"created_at":n.created_at,"read":n.read_at is not None,"document":n.document_path or None}

@never_cache
@api_view(["GET"])
def listing(request):
    qs=inbox(request)
    unread=qs.filter(read_at__isnull=True).count()
    if request.query_params.get("unread")=="1": qs=qs.filter(read_at__isnull=True)
    page=Paginator(qs.select_related("organization").order_by("-created_at","-pk"),10).get_page(request.query_params.get("page",1))
    return Response({"items":[row(n) for n in page],"unread":unread,"page":page.number,"pages":page.paginator.num_pages,"count":page.paginator.count})

@never_cache
@api_view(["POST"])
def mark(request,pk):
    qs=inbox(request).filter(pk=pk)
    if not qs.exists(): raise NotFound()
    qs.filter(read_at__isnull=True).update(read_at=timezone.now())
    return Response({"unread":inbox(request).filter(read_at__isnull=True).count()})

@never_cache
@api_view(["POST"])
def mark_all(request):
    inbox(request).filter(read_at__isnull=True).update(read_at=timezone.now())
    return Response({"unread":inbox(request).filter(read_at__isnull=True).count()})
