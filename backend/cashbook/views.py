from datetime import date, timedelta
import re
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from organizations.services import audit, permission_codes
from properties.views import checked, founder, page, parse
from properties.models import Branch
from .models import CashDay, ManualOperation, Entry, METHODS, CATEGORIES
from .services import balance, post_manual, reverse_manual
from .exports import print_report, excel_report, print_day

EXPENSES={k for k,_ in CATEGORIES}-{ "other_income","transfer","opening" }
ACCESS={"cash.view","cash.manage","expense.create","expense.approve","report.financial"}

class CountInput(serializers.Serializer):
    count=serializers.IntegerField(min_value=0,max_value=10**12)
    reason=serializers.CharField(max_length=500,allow_blank=True,required=False)

class ManualInput(serializers.Serializer):
    request_key=serializers.UUIDField()
    kind=serializers.ChoiceField(choices=["income","expense","transfer","opening"])
    method=serializers.ChoiceField(choices=METHODS)
    destination=serializers.ChoiceField(choices=METHODS,allow_blank=True,required=False)
    amount=serializers.IntegerField(min_value=1,max_value=10**12)
    category=serializers.ChoiceField(choices=CATEGORIES)
    note=serializers.CharField(max_length=500)
    external_reference=serializers.CharField(max_length=100,allow_blank=True,required=False)

class DecisionInput(serializers.Serializer):
    action=serializers.ChoiceField(choices=["approve","reject","reverse"])
    reason=serializers.CharField(max_length=500,allow_blank=True,required=False)

def access(request,org_id,code=None,lock=False):
    org,m=checked(request,org_id,code,lock=lock)
    codes=permission_codes(m)
    # Access to financial details always requires cash.view; operations need explicit grants too.
    if "cash.view" not in codes: raise PermissionDenied("Accès à la caisse non autorisé.")
    return org,m,codes

def branches(org,m):
    qs=Branch.objects.filter(organization=org)
    return qs if founder(org,m) else qs.filter(members=m)

def branch_for(org,m,pk,active=False):
    qs=branches(org,m)
    if active: qs=qs.filter(active=True)
    b=qs.filter(pk=pk).first()
    if not b: raise NotFound()
    return b

def selected(request,org,m):
    qs=branches(org,m)
    raw=request.query_params.get("branch","")
    if raw:
        try: pk=int(raw)
        except ValueError: raise ValidationError("Agence invalide.")
        return qs.filter(pk=branch_for(org,m,pk).pk)
    return qs

def daterange(request):
    today=timezone.localdate()
    start=request.query_params.get("start",today.isoformat());end=request.query_params.get("end",today.isoformat())
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",start) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",end): raise ValueError()
        a,b=date.fromisoformat(start),date.fromisoformat(end)
        if a>b or b>today: raise ValueError()
    except ValueError: raise ValidationError("Période invalide (dates passées ou aujourd’hui).")
    return a,b

def filtered(request,bs):
    a,b=daterange(request)
    qs=Entry.objects.filter(branch__in=bs,event_at__date__range=(a,b))
    method=request.query_params.get("method","")
    if method:
        if method not in dict(METHODS): raise ValidationError("Compte invalide.")
        qs=qs.filter(method=method)
    q=request.query_params.get("q","").strip()[:100]
    if q: qs=qs.filter(Q(label__icontains=q)|Q(manual__note__icontains=q)|Q(rental__note__icontains=q)|Q(manual__reference__icontains=q)|Q(rental__reference__icontains=q)|Q(rental__lease__property__name__icontains=q)|Q(payout__reference__icontains=q)|Q(payout__note__icontains=q)|Q(payout__landlord__first_name__icontains=q)|Q(payout__landlord__last_name__icontains=q)|Q(payout__landlord__company_name__icontains=q)|Q(sale_operation__reference__icontains=q)|Q(sale_operation__note__icontains=q)|Q(sale_operation__sale__snapshot__asset__icontains=q)|Q(sale_operation__sale__snapshot__buyer__icontains=q)|Q(sale_operation__sale__snapshot__seller__icontains=q))
    return qs

def total(qs):
    return qs.aggregate(total=Sum("amount"))["total"] or 0

def stats(qs):
    # Transfers and initial funds affect account balances but are not outside receipts/expenses.
    flows=qs.exclude(category__in=["transfer","opening"])
    return {"inflows":total(flows.filter(amount__gt=0)),"outflows":-total(flows.filter(amount__lt=0)),
            "net":total(qs),"transfers_net":total(qs.filter(category="transfer")),"opening_net":total(qs.filter(category="opening"))}

def entry_data(e):
    manual=e.manual
    rent=e.rental
    payout=e.payout
    sale=e.sale_operation
    return {"id":e.pk,"branch":e.branch.name,"method":e.method,"amount":e.amount,"category":e.category,"label":e.label,
            "reference":str((manual or rent or payout or sale).reference),"event_at":e.event_at,"actor":e.actor.display_name or e.actor.username,
            "note":(manual or rent or payout or sale).note,"correction":e.leg>=(3 if manual else 2),
            "source":"manual" if manual else "rental" if rent else "payout" if payout else "sale","property":rent.lease.property.name if rent else sale.sale.snapshot["asset"] if sale else ""}

def manual_data(o):
    return {"id":o.pk,"reference":str(o.reference),"branch":o.branch.name,"kind":o.kind,"method":o.method,"destination":o.destination,
            "amount":o.amount,"category":o.category,"note":o.note,"external_reference":o.external_reference,"state":o.state,
            "actor":o.actor.display_name or o.actor.username,"created_at":o.created_at,"decision_reason":o.decision_reason,
            "decided_at":o.decided_at}

def today_or_open(b):
    return b.cash_days.filter(closed_at__isnull=True).order_by("day").first() or b.cash_days.filter(day=timezone.localdate()).first()

def day_data(b,d):
    if not d: return {"branch_id":b.pk,"branch":b.name,"day":timezone.localdate(),"state":"not_open","expected":balance(b,"cash")}
    return {"branch_id":b.pk,"branch":b.name,"day":d.day,"state":"closed" if d.closed_at else "open","opening_count":d.opening_count,
            "opening_expected":d.opening_expected,"opening_difference":d.opening_count-d.opening_expected,"opening_reason":d.opening_reason,
            "expected":d.closing_expected if d.closed_at else balance(b,"cash"),"closing_count":d.closing_count,
            "closing_difference":d.closing_count-d.closing_expected if d.closed_at else None,"closing_reason":d.closing_reason,"opened_at":d.opened_at,"closed_at":d.closed_at,"opened_by":d.opened_by.display_name or d.opened_by.username,"closed_by":(d.closed_by.display_name or d.closed_by.username) if d.closed_by else ""}

@never_cache
@api_view(["GET"])
@transaction.atomic
def overview(request,org_id):
    org,m,_=access(request,org_id,lock=True)
    bs=selected(request,org,m);a,b=daterange(request)
    qs=Entry.objects.filter(branch__in=bs)
    period=qs.filter(event_at__date__range=(a,b))
    accounts=[{"method":k,"label":label,"balance":total(qs.filter(method=k)),
               "opening":total(qs.filter(method=k,event_at__date__lt=a)),"closing":total(qs.filter(method=k,event_at__date__lte=b))}
              for k,label in METHODS]
    breakdown=[{"category":k,"label":label,"net":total(period.filter(category__in=keys))} for k,label,keys in [("rent","Loyers encaissés (nets des corrections)",["rent"]),("deposit","Flux de cautions (nets des restitutions)",["deposit","refund_deposit"]),("advance","Flux d’avances (nets des restitutions)",["advance","refund_advance"]),("other_income","Autres recettes (nettes)",["other_income"]),("sale_payment","Ventes encaissées (nettes)",["sale_payment"]),("sale_remit","Reversements vendeurs (nets)",["sale_remit"])]]
    return Response({**stats(period),"breakdown":breakdown,"accounts":accounts,"initial":total(qs.filter(event_at__date__lt=a)),
                     "closing":total(qs.filter(event_at__date__lte=b)),"current":total(qs),
                     "branches":[{"id":x.pk,"name":x.name,"active":x.active} for x in branches(org,m).order_by("-is_main","name")],
                     "days":[day_data(x,today_or_open(x)) for x in bs.filter(Q(active=True)|Q(cash_days__closed_at__isnull=True,cash_days__isnull=False)).distinct().order_by("name")]})

@never_cache
@api_view(["GET"])
def journal(request,org_id):
    org,m,_=access(request,org_id)
    qs=filtered(request,selected(request,org,m)).select_related("branch","actor","manual","rental__lease__property","payout","sale_operation__sale")
    return page(request,qs.order_by("-event_at","-id"),entry_data)

@never_cache
@api_view(["GET"])
def days(request,org_id):
    org,m,_=access(request,org_id);a,b=daterange(request)
    qs=CashDay.objects.filter(branch__in=selected(request,org,m),day__range=(a,b)).select_related("branch")
    return page(request,qs.order_by("-day","branch_id"),lambda d:day_data(d.branch,d))

@never_cache
@api_view(["POST"])
def open_day(request,org_id,branch_id):
    d=parse(CountInput,request)
    with transaction.atomic():
        org,m,_=access(request,org_id,"cash.manage",True)
        b=branch_for(org,m,branch_id,True);today=timezone.localdate()
        if b.cash_days.filter(day=today).exists(): raise ValidationError("Cette journée a déjà été ouverte.")
        if b.cash_days.filter(closed_at__isnull=True).exists(): raise ValidationError("Clôturez d’abord la journée précédente depuis la rubrique Caisse.")
        expected=balance(b,"cash");reason=d.get("reason","")
        if d["count"]!=expected and not reason: raise ValidationError("Justifiez l’écart à l’ouverture.")
        obj=CashDay.objects.create(branch=b,day=today,opening_count=d["count"],opening_expected=expected,opening_reason=reason,opened_by=request.user)
        audit(org,request.user,"cash.opened",obj.pk,{"branch":b.pk,"count":d["count"],"expected":expected})
    return Response(day_data(b,obj),status=201)

@never_cache
@api_view(["POST"])
def close_day(request,org_id,branch_id):
    d=parse(CountInput,request)
    with transaction.atomic():
        org,m,_=access(request,org_id,"cash.manage",True);b=branch_for(org,m,branch_id)
        obj=b.cash_days.filter(closed_at__isnull=True).order_by("day").first()
        if not obj: raise ValidationError("Aucune journée ouverte.")
        expected=balance(b,"cash");reason=d.get("reason","")
        if d["count"]!=expected and not reason: raise ValidationError("Justifiez l’écart à la clôture.")
        obj.closing_count=d["count"];obj.closing_expected=expected;obj.closing_reason=reason;obj.closed_by=request.user;obj.closed_at=timezone.now()
        obj.save(update_fields=["closing_count","closing_expected","closing_reason","closed_by","closed_at"])
        audit(org,request.user,"cash.closed",obj.pk,{"branch":b.pk,"count":d["count"],"expected":expected})
    return Response(day_data(b,obj))

@never_cache
@api_view(["GET"])
def manuals(request,org_id):
    org,m,_=access(request,org_id)
    qs=ManualOperation.objects.filter(branch__in=selected(request,org,m)).select_related("branch","actor")
    state=request.query_params.get("state","")
    if state:
        if state not in ("pending","posted","void","rejected"): raise ValidationError("Statut invalide.")
        qs=qs.filter(state=state)
    return page(request,qs.order_by("-created_at","-id"),manual_data)

@never_cache
@api_view(["POST"])
def create_manual(request,org_id,branch_id):
    d=parse(ManualInput,request)
    kind=d["kind"];destination=d.get("destination","")
    with transaction.atomic():
        org,m,_=access(request,org_id,"expense.create" if kind=="expense" else "cash.manage",True)
        b=branch_for(org,m,branch_id,True)
        old=ManualOperation.objects.filter(branch=b,request_key=d["request_key"]).first()
        if old:
            if any(getattr(old,k)!=d.get(k,"") for k in ("kind","method","destination","amount","category","note","external_reference")):
                raise ValidationError("Clé d’opération déjà utilisée.")
            return Response(manual_data(old))
        if kind=="transfer":
            if not destination or destination==d["method"] or d["category"]!="transfer": raise ValidationError("Choisissez deux comptes distincts.")
        elif destination: raise ValidationError("Destination réservée aux transferts.")
        if kind=="expense" and d["category"] not in EXPENSES or kind=="income" and d["category"]!="other_income" or kind=="opening" and d["category"]!="opening":
            raise ValidationError("Catégorie incompatible.")
        try:
            with transaction.atomic():
                o=ManualOperation.objects.create(branch=b,actor=request.user,**d)
        except IntegrityError: raise ValidationError("Clé déjà utilisée ou fonds initiaux déjà saisis.")
        if kind!="expense":
            post_manual(o,request.user)
            o.state="posted";o.decided_by=request.user;o.decided_at=timezone.now();o.save(update_fields=["state","decided_by","decided_at"])
        audit(org,request.user,"cash.manual_created",o.pk,{"kind":kind,"amount":o.amount,"branch":b.pk})
    return Response(manual_data(o),status=201)

@never_cache
@api_view(["POST"])
def decide(request,org_id,operation_id):
    d=parse(DecisionInput,request);action=d["action"];reason=d.get("reason","")
    with transaction.atomic():
        org,m,codes=access(request,org_id,lock=True)
        o=ManualOperation.objects.filter(branch__in=branches(org,m),pk=operation_id).select_related("branch","actor").first()
        if not o: raise NotFound()
        code="expense.approve" if o.kind=="expense" else "cash.manage"
        if code not in codes: raise PermissionDenied()
        if action in ("approve","reject"):
            if o.kind!="expense" or o.state!="pending": raise ValidationError("Dépense non modifiable.")
            if action=="approve":
                if not o.branch.active: raise ValidationError("Agence inactive.")
                if o.actor_id==request.user.pk and not founder(org,m): raise PermissionDenied("Un autre responsable doit valider cette dépense.")
                post_manual(o,request.user);o.state="posted"
            else:
                if not reason: raise ValidationError("Motif obligatoire.")
                o.state="rejected"
        else:
            if o.state!="posted" or o.kind=="opening": raise ValidationError("Cette opération ne peut pas être annulée.")
            if not reason: raise ValidationError("Motif obligatoire.")
            reverse_manual(o,request.user);o.state="void"
            from payouts.services import reverse_charge
            reverse_charge(o,request.user,reason)
        o.decided_by=request.user;o.decided_at=timezone.now();o.decision_reason=reason
        o.save(update_fields=["state","decided_by","decided_at","decision_reason"])
        audit(org,request.user,"cash.manual_"+action,o.pk,{"reason":reason})
    return Response(manual_data(o))

@never_cache
@api_view(["GET"])
@transaction.atomic
def report(request,org_id):
    org,m,_=access(request,org_id,"report.financial",True)
    bs=selected(request,org,m);a,b=daterange(request)
    qs=filtered(request,bs).select_related("branch","actor","manual","rental__lease__property","payout","sale_operation__sale").order_by("event_at","id")
    if qs.count()>10000: raise ValidationError("Réduisez la période : 10 000 écritures maximum par export.")
    rows=[entry_data(e) for e in qs]
    audit(org,request.user,"cash.report_exported",org.pk,{"start":str(a),"end":str(b)})
    if request.query_params.get("export")=="xlsx": return excel_report(org.name,a,b,rows)
    paper=request.query_params.get("paper","portrait")
    if paper not in ("portrait","landscape"): raise ValidationError("Orientation invalide.")
    return print_report(org.name,a,b,rows,paper)

@never_cache
@api_view(["GET"])
@transaction.atomic
def day_report(request,org_id,branch_id,day):
    org,m,_=access(request,org_id,"report.financial",True)
    b=branch_for(org,m,branch_id)
    try: target=date.fromisoformat(day)
    except ValueError: raise NotFound()
    obj=b.cash_days.filter(day=target,closed_at__isnull=False).first()
    if not obj: raise NotFound()
    audit(org,request.user,"cash.day_report_printed",obj.pk)
    return print_day(org.name,day_data(b,obj))
