from datetime import date
import re
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum, F, Value, BigIntegerField
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.utils import timezone
from django.utils.html import format_html
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from organizations.services import audit, permission_codes
from properties.views import checked, founder, page, parse
from leases.models import Lease
from clients.views import name as client_name
from .models import RentDue, Operation
from .services import generate, totals, paid, check_operation, check_void

READ={"rent.collect","rent.reverse","receipt.print"}
OUT={"refund_deposit","retain_deposit","refund_advance"}
INTERNAL={"apply","retain_deposit"}

class OperationInput(serializers.Serializer):
    request_key=serializers.UUIDField()
    kind=serializers.ChoiceField(choices=Operation._meta.get_field("kind").choices)
    amount=serializers.IntegerField(min_value=1,max_value=10**12)
    due_id=serializers.IntegerField(min_value=1,max_value=2**63-1,allow_null=True,required=False)
    method=serializers.ChoiceField(choices=Operation._meta.get_field("method").choices)
    note=serializers.CharField(max_length=500,allow_blank=True,required=False)
    external_reference=serializers.CharField(max_length=100,allow_blank=True,required=False)

class ReasonInput(serializers.Serializer):
    reason=serializers.CharField(max_length=500)

def access(request,org_id,code=None,lock=False):
    org,m=checked(request,org_id,code,lock=lock)
    codes=permission_codes(m)
    if not codes & READ: raise PermissionDenied()
    # Assigned tenant is the recouvrement scope; no global financial access for employees.
    return org,m,codes

def scoped(org,m):
    qs=Lease.objects.filter(organization=org,tenant__organization=org,property__organization=org,status__in=["active","ended"])
    if not founder(org,m): qs=qs.filter(tenant__members=m)
    return qs.select_related("tenant","property","unit")

def find(org,m,pk):
    l=scoped(org,m).filter(pk=pk).first()
    if not l: raise NotFound()
    return l

def lease_info(l):
    s=l.snapshot or {}
    return {"id":l.pk,"reference":str(l.reference),"tenant":s.get("tenant",client_name(l.tenant)),"property":s.get("property",l.property.name),
            "unit":s.get("unit",l.unit.name if l.unit else None),"phone":l.tenant.whatsapp or l.tenant.phone,
            "status":l.status,"rent":l.rent_xof,"deposit_planned":l.deposit_xof,"advance_planned":l.advance_xof}

def lease_data(l):
    return {**lease_info(l),**totals(l)}

def with_paid(qs):
    return qs.annotate(paid_total=Coalesce(Sum("operations__amount",filter=Q(operations__voided_at__isnull=True)),Value(0),output_field=BigIntegerField()))

def due_data(d):
    amount_paid=getattr(d,"paid_total",None)
    if amount_paid is None: amount_paid=paid(d)
    rest=d.amount-amount_paid
    late=rest>0 and d.due_on<timezone.localdate()
    return {"id":d.pk,"lease":lease_info(d.lease),"period":d.period,"due_on":d.due_on,"amount":d.amount,"paid":amount_paid,"remaining":rest,"advance_balance":totals(d.lease)["advance_balance"],
            "status":"paid" if not rest else "partial" if amount_paid else "unpaid","late":late}

def operation_data(o):
    return {"id":o.pk,"reference":str(o.reference),"lease":lease_info(o.lease),"due_id":o.due_id,"period":o.due.period if o.due_id else None,
            "kind":o.kind,"method":o.method,"amount":o.amount,"note":o.note,"external_reference":o.external_reference,
            "created_at":o.created_at,"actor":o.actor.display_name or o.actor.username,"voided_at":o.voided_at,"void_reason":o.void_reason}

def search_leases(request,qs):
    q=request.query_params.get("q","").strip()[:100]
    if q: qs=qs.filter(Q(tenant__first_name__icontains=q)|Q(tenant__last_name__icontains=q)|Q(tenant__company_name__icontains=q)|Q(property__name__icontains=q)|Q(unit__name__icontains=q)|Q(reference__icontains=q))
    return qs

@never_cache
@api_view(["GET"])
def lease_list(request,org_id):
    org,m,_=access(request,org_id)
    return page(request,search_leases(request,scoped(org,m)).order_by("-created_at","id"),lease_data)

def filter_dates(request,qs):
    """Inclusive contractual due dates; never a payment date or historical balance filter."""
    start=request.query_params.get("start","")
    end=request.query_params.get("end","")
    if not start and not end: return qs
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",start) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",end):
            raise ValueError()
        first,last=date.fromisoformat(start),date.fromisoformat(end)
        if first>last: raise ValueError()
    except ValueError:
        raise ValidationError("Choisissez une période valide avec une date de début et une date de fin.")
    return qs.filter(due_on__range=(first,last))

@never_cache
@api_view(["GET"])
def dues(request,org_id):
    org,m,_=access(request,org_id)
    qs=with_paid(RentDue.objects.filter(lease__in=search_leases(request,scoped(org,m))).select_related("lease__tenant","lease__property","lease__unit"))
    qs=filter_dates(request,qs)
    state=request.query_params.get("status","")
    if state=="paid": qs=qs.filter(paid_total=F("amount"))
    elif state=="partial": qs=qs.filter(paid_total__gt=0,paid_total__lt=F("amount"))
    elif state=="unpaid": qs=qs.filter(paid_total=0)
    elif state=="remaining": qs=qs.filter(paid_total__lt=F("amount"))
    elif state=="late": qs=qs.filter(paid_total__lt=F("amount"),due_on__lt=timezone.localdate())
    elif state: raise ValidationError("Statut invalide.")
    return page(request,qs.order_by("-period","due_on","id"),due_data)

@never_cache
@api_view(["GET"])
def summary(request,org_id):
    org,m,_=access(request,org_id)
    qs=with_paid(filter_dates(request,RentDue.objects.filter(lease__in=search_leases(request,scoped(org,m)))))
    # Current settlement of matching due dates; not a cash-flow or as-of report.
    aggregate=qs.aggregate(expected=Sum("amount"),paid=Sum("paid_total"))
    expected=aggregate["expected"] or 0
    settled=aggregate["paid"] or 0
    late=qs.filter(due_on__lt=timezone.localdate(),paid_total__lt=F("amount")).aggregate(total=Sum(F("amount")-F("paid_total")))["total"] or 0
    return Response({"expected":expected,"paid":settled,"remaining":expected-settled,"late":late})

@never_cache
@api_view(["POST"])
def sync(request,org_id,lease_id):
    with transaction.atomic():
        org,m,_=access(request,org_id,"rent.collect",True)
        l=find(org,m,lease_id)
        count=generate(l)
        if count: audit(org,request.user,"rent.generated",l.pk,{"count":count})
    return Response({"generated":count})

@never_cache
@api_view(["GET","POST"])
def operations(request,org_id,lease_id):
    if request.method=="GET":
        org,m,_=access(request,org_id)
        l=find(org,m,lease_id)
        return page(request,l.rent_operations.select_related("lease__tenant","lease__property","lease__unit","due","actor").order_by("-created_at","-id"),operation_data)
    d=parse(OperationInput,request)
    kind=d["kind"];amount=d["amount"];note=d.get("note","")
    with transaction.atomic():
        org,m,codes=access(request,org_id,"rent.reverse" if kind in OUT else "rent.collect",True)
        l=find(org,m,lease_id)
        due_id=d.get("due_id")
        existing=Operation.objects.filter(request_key=d["request_key"],lease=l).first()
        if existing:
            if (existing.kind,existing.amount,existing.due_id,existing.method,existing.note,existing.external_reference)!=(kind,amount,due_id,d["method"],note,d.get("external_reference","")):
                raise ValidationError("Cette clé d’opération a déjà été utilisée.")
            return Response(operation_data(existing))
        if kind in INTERNAL and d["method"]!="internal" or kind not in INTERNAL and d["method"]=="internal":
            raise ValidationError("Mode de paiement incompatible.")
        if (kind in ("rent","apply"))!=(due_id is not None): raise ValidationError("Échéance invalide.")
        due=l.rent_dues.filter(pk=due_id).first() if due_id else None
        check_operation(l,due,kind,amount,note)
        try:
            with transaction.atomic():
                o=Operation.objects.create(lease=l,due=due,request_key=d["request_key"],kind=kind,amount=amount,method=d["method"],note=note,external_reference=d.get("external_reference",""),actor=request.user)
        except IntegrityError:
            raise ValidationError("Clé d’opération déjà utilisée.")
        from cashbook.services import post_rental
        post_rental(o)
        from payouts.services import post_share
        post_share(o)
        audit(org,request.user,"rent.operation_created",o.pk,{"kind":kind,"amount":amount,"lease_id":l.pk})
        from notifications.services import rent_notice
        rent_notice(o)
    return Response(operation_data(o),status=201)

def get_op(org,m,pk):
    o=Operation.objects.filter(pk=pk,lease__in=scoped(org,m)).select_related("lease__tenant","lease__property","lease__unit","due","actor").first()
    if not o: raise NotFound()
    return o

@never_cache
@api_view(["POST"])
def reverse(request,org_id,operation_id):
    with transaction.atomic():
        org,m,_=access(request,org_id,"rent.reverse",True)
        o=get_op(org,m,operation_id)
        if o.voided_at: raise ValidationError("Opération déjà annulée.")
        reason=parse(ReasonInput,request)["reason"]
        check_void(o)
        o.voided_at=timezone.now();o.voided_by=request.user;o.void_reason=reason
        o.save(update_fields=["voided_at","voided_by","void_reason"])
        from cashbook.services import reverse_rental
        reverse_rental(o)
        from payouts.services import reverse_share
        reverse_share(o)
        audit(org,request.user,"rent.operation_reversed",o.pk,{"reason":reason})
        from notifications.services import rent_notice
        rent_notice(o,reversed=True)
    return Response(operation_data(o))

@never_cache
@api_view(["GET"])
def receipt(request,org_id,operation_id):
    org,m,_=access(request,org_id,"receipt.print")
    o=get_op(org,m,operation_id);l=o.lease;s=l.snapshot or {};info=lease_info(l)
    sizes={"a4":"A4 portrait","a5":"A5 portrait","compact":"80mm 180mm"}
    # DRF reserves ?format= for response renderer negotiation.
    size=request.query_params.get("paper","a5")
    if size not in sizes: raise ValidationError("Format invalide.")
    logo=s.get("logo","")
    img=format_html('<img src="{}" alt="Logo">',logo) if logo.startswith(("data:image/png;base64,","data:image/jpeg;base64,")) else ""
    title="Reçu de paiement" if o.kind in ("rent","deposit","advance") else "Justificatif d’opération"
    state="ANNULÉ — "+o.void_reason if o.voided_at else "Enregistré"
    period=o.due.period.strftime("%m/%Y") if o.due else "—"
    amount=f"{o.amount:,}".replace(","," ")+" FCFA"
    html=format_html("""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{}</title><style>
    @page{{size:{};margin:8mm}}*{{box-sizing:border-box}}body{{font:13px system-ui,sans-serif;color:#172b26;max-width:640px;margin:20px auto;padding:12px;overflow-wrap:anywhere}}header{{display:flex;gap:12px;align-items:center;border-bottom:2px solid #103d35;padding-bottom:10px}}img{{max-width:75px;max-height:60px;object-fit:contain}}h1{{font-size:20px;color:#103d35}}p{{line-height:1.5;white-space:pre-wrap}}dl{{display:grid;grid-template-columns:1fr 1.4fr;gap:6px}}dt{{color:#52665e}}dd{{margin:0;font-weight:600}}.amount{{padding:10px;border:1px solid #103d35;font-size:21px;font-weight:700}}.state{{font-weight:700;border:1px solid #999;padding:8px}}.signature{{margin-top:18px;border:1px solid #999;min-height:55px;padding:8px;break-inside:avoid}}@media print{{body{{margin:0;padding:0;max-width:none}}.screen{{display:none}}}}
    </style></head><body><p class="screen">Ctrl+P ou Imprimer → enregistrer en PDF.</p><header>{}<div><strong>{}</strong><p>{}</p></div></header><h1>{}</h1><p class="state">{}</p><p>Référence : {}</p><dl><dt>Date</dt><dd>{}</dd><dt>Locataire</dt><dd>{}</dd><dt>Bien</dt><dd>{} {}</dd><dt>Nature</dt><dd>{}</dd><dt>Période</dt><dd>{}</dd><dt>Mode</dt><dd>{}</dd><dt>Référence externe</dt><dd>{}</dd><dt>Enregistré par</dt><dd>{}</dd></dl><p class="amount">{}</p><p>Observation : {}</p><div class="signature">Signature / cachet</div></body></html>""",
    title,sizes[size],img,s.get("organization",org.name),s.get("header",""),title,state,o.reference,timezone.localtime(o.created_at).strftime("%d/%m/%Y %H:%M"),info["tenant"],info["property"],info["unit"] or "",o.get_kind_display(),period,o.get_method_display(),o.external_reference or "—",o.actor.display_name or o.actor.username,amount,o.note or "—")
    audit(org,request.user,"rent.receipt_printed",o.pk)
    r=HttpResponse(html,content_type="text/html; charset=utf-8")
    r["Content-Security-Policy"]="default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    r["X-Content-Type-Options"]="nosniff"
    return r
