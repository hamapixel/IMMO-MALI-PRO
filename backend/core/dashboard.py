"""Read-only operational overview; use the same scopes as the business screens."""
from datetime import datetime, time, timedelta
from django.db.models import Count, F, Sum, OuterRef, Subquery, BigIntegerField, Value
from django.db.models.functions import TruncMonth, Coalesce
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view
from rest_framework.response import Response
from properties.views import checked, visible
from properties.models import Unit
from organizations.services import permission_codes
from rentals import views as rents
from rentals.models import RentDue, Operation
from cashbook.views import branches
from cashbook.models import Entry
from sales.views import scoped as scoped_sales
from sales.models import Operation as SaleOperation

def total(qs,field="amount"):
    return qs.aggregate(value=Sum(field))["value"] or 0

def month_offset(day,offset):
    y,m=divmod(day.year*12+day.month-1+offset,12)
    return day.replace(year=y,month=m+1,day=1)

def day_start(day):
    return timezone.make_aware(datetime.combine(day,time.min))

@never_cache
@api_view(["GET"])
def dashboard(request,org_id):
    org,member=checked(request,org_id)
    codes=permission_codes(member)
    today=timezone.localdate()
    start=today.replace(day=1)
    tomorrow=day_start(today+timedelta(days=1))
    data={"date":today.isoformat(),"property":None,"rent":None,"cash":None,"sales":None}
    if "property.view" in codes:
        props=visible(org,member)
        counts={}
        for qs in (props.filter(container=False),Unit.objects.filter(property__in=props,property__container=True)):
            for row in qs.values("status").annotate(n=Count("pk")):
                counts[row["status"]]=counts.get(row["status"],0)+row["n"]
        data["property"]={"total":sum(counts.values()),"available":counts.get("available",0),"occupied":counts.get("occupied",0),"maintenance":counts.get("maintenance",0),"other":sum(v for k,v in counts.items() if k not in ("available","occupied","maintenance"))}
    if codes & rents.READ:
        leases=rents.scoped(org,member)
        active=leases.filter(status="active")
        paid=Operation.objects.filter(due_id=OuterRef("pk"),voided_at__isnull=True).order_by().values("due_id").annotate(value=Sum("amount")).values("value")
        dues=RentDue.objects.filter(lease__in=leases,due_on__lt=today).annotate(paid_total=Coalesce(Subquery(paid,output_field=BigIntegerField()),Value(0),output_field=BigIntegerField())).filter(amount__gt=F("paid_total"))
        late_stats=dues.aggregate(value=Sum(F("amount")-F("paid_total")),tenants=Count("lease__tenant_id",distinct=True))
        late=late_stats["value"] or 0
        late_count=late_stats["tenants"]
        payments=Operation.objects.filter(lease__in=leases,kind="rent",voided_at__isnull=True,created_at__gte=day_start(month_offset(today,-5)),created_at__lt=tomorrow)
        buckets={row["month"].date():row["value"] for row in payments.annotate(month=TruncMonth("created_at")).values("month").annotate(value=Sum("amount")).order_by()}
        trend=[{"month":month_offset(today,i).isoformat(),"amount":buckets.get(month_offset(today,i),0)} for i in range(-5,1)]
        data["rent"]={"active_leases":active.count(),"active_tenants":active.values("tenant_id").distinct().count(),"late":late,"late_tenants":late_count,"received":trend[-1]["amount"],"trend":trend}
    if "cash.view" in codes:
        entries=Entry.objects.filter(branch__in=branches(org,member),event_at__lt=tomorrow)
        data["cash"]={"balance":total(entries)}
    if {"land.view","cash.view"}.issubset(codes):
        sales=scoped_sales(org,member)
        data["sales"]={"active":sales.filter(state="active").count(),"received":total(SaleOperation.objects.filter(sale__in=sales.exclude(state="cancelled"),kind="payment",voided_at__isnull=True,created_at__gte=day_start(start),created_at__lt=tomorrow))}
    return Response(data)
