import logging
from celery import shared_task
from django.db.models import F
from django.utils import timezone
from .models import LiveSubscriptionCheckout
from . import live

logger = logging.getLogger(__name__)

@shared_task(ignore_result=True)
def reconcile_live():
    if not live.configured():
        return
    # Bounded work per tick; ambiguous creates require manual reconciliation.
    ids = list(LiveSubscriptionCheckout.objects.filter(state="pending", provider_id__isnull=False).order_by(F("checked_at").asc(nulls_first=True), "created_at").values_list("pk", flat=True)[:5])
    for pk in ids:
        try:
            p = LiveSubscriptionCheckout.objects.select_related("plan", "payer").get(pk=pk)
            live.reconcile(p)
        except Exception:
            LiveSubscriptionCheckout.objects.filter(pk=pk, state="pending").update(checked_at=timezone.now())
            logger.warning("SasPay reconciliation deferred for checkout %s", pk)
