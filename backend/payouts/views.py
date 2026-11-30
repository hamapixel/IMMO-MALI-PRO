from collections import defaultdict
from datetime import date,timedelta
from django.db import IntegrityError,transaction
from django.db.models import Q,Sum
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound,PermissionDenied,ValidationError
from rest_framework.response import Response
from organizations.services import audit,permission_codes
from properties.views import checked,founder,page,parse
from properties.models import Branch
from clients.models import Client
from cashbook.models import ManualOperation,METHODS
from .models import Share,Payout,Charge
from .services import owner_balance,post_payout,total
from .exports import statement_report,payout_receipt

class PayoutInput(serializers.Serializer):
    branch_id=serializers.IntegerField(min_value=1)
    landlord_id=serializers.IntegerField(min_value=1)
    request_key=serializers.UUIDField()
    amount=serializers.IntegerField(min_value=1,max_value=10**12)
    method=serializers.ChoiceField(choices=METHODS)
    note=serializers.CharField(max_length=500)
    external_reference=serializers.CharField(max_length=100,allow_blank=True,required=False,default="")

class DecisionInput(serializers.Serializer):
    action=serializers.ChoiceField(choices=["pay","reject","reverse"])
    confirmed=serializers.BooleanField(default=False)
    reason=serializers.CharField(max_length=500,allow_blank=True,required=False,default="")

class ChargeInput(serializers.Serializer):
    confirmed=serializers.BooleanField(default=False)
    expense_id=serializers.IntegerField(min_value=1)
    landlord_id=serializers.IntegerField(min_value=1)
    note=serializers.CharField(max_length=500)

def access(request,org_id,code=None,lock=False):
    org,m=checked(request,org_id,code,lock=lock)
    codes=permission_codes(m)
    if org.kind!="agency": raise PermissionDenied("Cette rubrique est réservée aux agences.")
    if "cash.view" not in codes or not codes.intersection({"payout.create","payout.approve","report.financial"}): raise PermissionDenied()
    return org,m,codes

def branches(org,m):
    qs=Branch.objects.filter(organization=org)
    return qs if founder(org,m) else qs.filter(members=m)

def branch_for(org,m,pk):
    b=branches(org,m).filter(pk=pk).first()
    if not b: raise NotFound()
    return b

def landlord_for(org,b,pk):
    l=Client.objects.filter(organization=org,is_landlord=True,pk=pk,owner_shares__branch=b).distinct().first()
    if not l: raise NotFound()
    return l

def name(l):
    return l.company_name if l.kind=="company" else " ".join(filter(None,[l.first_name,l.last_name]))

def range_for(request):
    try:
        a=date.fromisoformat(request.query_params.get("start","1900-01-01"));b=date.fromisoformat(request.query_params.get("end",timezone.localdate().isoformat()))
        if a>b or b>timezone.localdate(): raise ValueError()
    except (TypeError,ValueError): raise ValidationError("Période invalide.")
    return a,b

def selected(request,org,m):
    bs=branches(org,m)
    raw=request.query_params.get("branch","")
    if raw:
        try: pk=int(raw)
        except ValueError: raise ValidationError("Agence invalide.")
        bs=bs.filter(pk=branch_for(org,m,pk).pk)
    ls=Client.objects.filter(organization=org,is_landlord=True)
    q=request.query_params.get("q","").strip()[:100]
    if q: ls=ls.filter(Q(first_name__icontains=q)|Q(last_name__icontains=q)|Q(company_name__icontains=q)|Q(phone__icontains=q)|Q(reference__icontains=q))
    return bs,ls

def paginate(request,rows):
    try: n=max(1,int(request.query_params.get("page",1)))
    except (TypeError,ValueError): raise ValidationError("Page invalide.")
    count=len(rows);pages=max(1,(count+11)//12);n=min(n,pages)
    return Response({"items":rows[(n-1)*12:n*12],"count":count,"page":n,"pages":pages})

def grouped(bs,ls):
    data=defaultdict(lambda:dict(gross=0,commission=0,charges=0,paid=0,pending=0))
    ss=Share.objects.filter(branch__in=bs,landlord__in=ls)
    for x in ss.values("branch_id","landlord_id").annotate(g=Sum("gross"),c=Sum("commission")):
        data[x["branch_id"],x["landlord_id"]].update(gross=x["g"],commission=x["c"])
    for x in Charge.objects.filter(expense__branch__in=bs,landlord__in=ls,voided_at__isnull=True).values("expense__branch_id","landlord_id").annotate(n=Sum("expense__amount")):
        data[x["expense__branch_id"],x["landlord_id"]]["charges"]=x["n"]
    for x in Payout.objects.filter(branch__in=bs,landlord__in=ls,state__in=["paid","pending"]).values("branch_id","landlord_id","state").annotate(n=Sum("amount")):
        data[x["branch_id"],x["landlord_id"]][x["state"]]=x["n"]
    bm={b.pk:b for b in bs};lm={l.pk:l for l in ls.filter(pk__in={key[1] for key in data})}
    rows=[]
    for (bid,lid),d in data.items():
        net=d["gross"]-d["commission"]-d["charges"]-d["paid"]
        rows.append(dict(d,branch_id=bid,branch=bm[bid].name,branch_active=bm[bid].active,landlord_id=lid,landlord=name(lm[lid]),reference=str(lm[lid].reference),balance=net,available=max(0,net-d["pending"])))
    return sorted(rows,key=lambda x:(x["landlord"].casefold(),x["branch"].casefold(),x["landlord_id"]))

def share_data(s):
    return {"id":s.pk,"event_at":s.event_at,"branch":s.branch.name,"property":s.operation.lease.property.name,"period":s.operation.due.period,
            "gross":s.gross,"commission":s.commission,"net":s.gross-s.commission,"kind":s.operation.kind,"correction":s.leg==2,
            "reference":str(s.operation.reference),"reason":s.review_reason,"rate_kind":s.commission_kind,"rate_value":str(s.commission_value)}

def payout_data(p):
    return {"id":p.pk,"reference":str(p.reference),"branch":p.branch.name,"branch_id":p.branch_id,"landlord":name(p.landlord),
            "landlord_id":p.landlord_id,"amount":p.amount,"method":p.method,"note":p.note,"external_reference":p.external_reference,
            "state":p.state,"created_at":p.created_at,"paid_at":p.paid_at,"decided_at":p.decided_at,"decision_reason":p.decision_reason,
            "actor":p.actor.display_name or p.actor.username}

def charge_data(c):
    return {"id":c.pk,"reference":str(c.expense.reference),"branch":c.expense.branch.name,"landlord":name(c.landlord),"amount":c.expense.amount,
            "note":c.note,"event_at":c.event_at,"voided_at":c.voided_at,"void_reason":c.void_reason}

def period_totals(bs,ls,a,b):
    ss=Share.objects.filter(branch__in=bs,landlord__in=ls,event_at__date__range=(a,b))
    pp=Payout.objects.filter(branch__in=bs,landlord__in=ls)
    cc=Charge.objects.filter(expense__branch__in=bs,landlord__in=ls)
    paid=total(pp.filter(paid_at__date__range=(a,b)),"amount")-total(pp.filter(state="void",decided_at__date__range=(a,b)),"amount")
    charges=total(cc.filter(event_at__date__range=(a,b)),"expense__amount")-total(cc.filter(voided_at__date__range=(a,b)),"expense__amount")
    return dict(gross=total(ss,"gross"),commission=total(ss,"commission"),paid=paid,charges=charges)

@never_cache
@api_view(["GET"])
@transaction.atomic
def overview(request,org_id):
    org,m,_=access(request,org_id,lock=True);bs,ls=selected(request,org,m);a,b=range_for(request)
    rows=grouped(bs,ls);review=Share.objects.filter(branch__in=bs,landlord__isnull=True)
    return Response({"period":period_totals(bs,ls,a,b),"balance":sum(x["balance"] for x in rows),"available":sum(x["available"] for x in rows),
        "pending":sum(x["pending"] for x in rows),"debt":sum(max(0,-x["balance"]) for x in rows),"review":total(review,"gross"),
        "review_count":review.filter(leg=1).count(),"branches":[{"id":x.pk,"name":x.name,"active":x.active} for x in branches(org,m).order_by("-is_main","name")]})

@never_cache
@api_view(["GET"])
@transaction.atomic
def accounts(request,org_id):
    org,m,_=access(request,org_id,lock=True);bs,ls=selected(request,org,m)
    return paginate(request,grouped(bs,ls))

@never_cache
@api_view(["GET"])
def review(request,org_id):
    org,m,_=access(request,org_id);bs,_=selected(request,org,m);a,b=range_for(request)
    qs=Share.objects.filter(branch__in=bs,landlord__isnull=True,event_at__date__range=(a,b)).select_related("branch","operation__lease__property","operation__due")
    return page(request,qs.order_by("-event_at","-id"),share_data)

@never_cache
@api_view(["GET","POST"])
def payouts(request,org_id):
    if request.method=="GET":
        org,m,_=access(request,org_id);bs,ls=selected(request,org,m)
        qs=Payout.objects.filter(branch__in=bs,landlord__in=ls).select_related("branch","landlord","actor")
        state=request.query_params.get("state","")
        if state:
            if state not in ("pending","paid","rejected","void"): raise ValidationError("Statut invalide.")
            qs=qs.filter(state=state)
        return page(request,qs.order_by("-created_at","-id"),payout_data)
    d=parse(PayoutInput,request)
    with transaction.atomic():
        org,m,_=access(request,org_id,"payout.create",True)
        b=branch_for(org,m,d["branch_id"]);l=landlord_for(org,b,d["landlord_id"])
        old=Payout.objects.filter(request_key=d["request_key"],branch=b,landlord=l).first()
        if old:
            if any(getattr(old,k)!=d[k] for k in ("amount","method","note","external_reference")): raise ValidationError("Clé d’opération déjà utilisée.")
            return Response(payout_data(old))
        if not b.active: raise ValidationError("Agence inactive.")
        if d["amount"]>owner_balance(b,l)["available"]: raise ValidationError("Montant supérieur au solde disponible, après réservations.")
        try:
            with transaction.atomic(): p=Payout.objects.create(**d,actor=request.user)
        except IntegrityError: raise ValidationError("Clé d’opération déjà utilisée.")
        audit(org,request.user,"payout.requested",p.pk,{"amount":p.amount,"branch":b.pk,"landlord":l.pk})
    return Response(payout_data(p),status=201)

def find_payout(org,m,pk):
    p=Payout.objects.filter(branch__in=branches(org,m),landlord__organization=org,pk=pk).select_related("branch","landlord","actor").first()
    if not p: raise NotFound()
    return p

@never_cache
@api_view(["POST"])
def decision(request,org_id,payout_id):
    d=parse(DecisionInput,request);action=d["action"];reason=d["reason"]
    if action in ("pay","reverse") and not d["confirmed"]: raise ValidationError("Confirmez la réalité du mouvement financier.")
    with transaction.atomic():
        org,m,_=access(request,org_id,"payout.approve",True)
        p=find_payout(org,m,payout_id)
        p.decided_at=timezone.now();p.decided_by=request.user;p.decision_reason=reason
        if action=="pay":
            if p.state!="pending" or not p.branch.active: raise ValidationError("Reversement non payable.")
            if p.actor_id==request.user.pk and not founder(org,m): raise PermissionDenied("Un autre responsable doit valider.")
            b=owner_balance(p.branch,p.landlord)
            if b["balance"]<b["pending"]: raise ValidationError("Solde insuffisant après corrections. Refusez les demandes excédentaires.")
            post_payout(p,request.user);p.state="paid";p.paid_at=p.decided_at;p.paid_by=request.user
        elif action=="reject":
            if p.state!="pending" or not reason: raise ValidationError("Demande en attente et motif obligatoires.")
            p.state="rejected"
        else:
            if p.state!="paid" or not reason: raise ValidationError("Reversement payé et motif obligatoires.")
            post_payout(p,request.user,True);p.state="void"
        p.save(update_fields=["state","paid_at","paid_by","decided_at","decided_by","decision_reason"])
        audit(org,request.user,"payout."+action,p.pk,{"reason":reason,"amount":p.amount})
    return Response(payout_data(p))

@never_cache
@api_view(["GET"])
def expenses(request,org_id,branch_id,landlord_id):
    org,m,codes=access(request,org_id,"payout.approve");b=branch_for(org,m,branch_id);landlord_for(org,b,landlord_id)
    if "expense.approve" not in codes: raise PermissionDenied()
    qs=ManualOperation.objects.filter(branch=b,kind="expense",state="posted",owner_charge__isnull=True)
    q=request.query_params.get("q","").strip()[:100]
    if q: qs=qs.filter(Q(note__icontains=q)|Q(reference__icontains=q))
    return page(request,qs.order_by("-decided_at","-id"),lambda e:{"id":e.pk,"amount":e.amount,"note":e.note,"reference":str(e.reference),"date":e.decided_at})

@never_cache
@api_view(["POST"])
def charge(request,org_id,branch_id):
    d=parse(ChargeInput,request)
    if not d["confirmed"]: raise ValidationError("Confirmez la prise en charge de la dépense par le bailleur.")
    with transaction.atomic():
        org,m,codes=access(request,org_id,"payout.approve",True);b=branch_for(org,m,branch_id);l=landlord_for(org,b,d["landlord_id"])
        if "expense.approve" not in codes: raise PermissionDenied()
        e=ManualOperation.objects.filter(branch=b,kind="expense",state="posted",pk=d["expense_id"]).first()
        if not e: raise NotFound()
        old=Charge.objects.filter(expense=e).first()
        if old:
            if old.landlord_id==l.pk and old.note==d["note"]: return Response(charge_data(old))
            raise ValidationError("Cette dépense est déjà imputée.")
        if e.amount>owner_balance(b,l)["available"]: raise ValidationError("Solde disponible du bailleur insuffisant.")
        c=Charge.objects.create(expense=e,landlord=l,note=d["note"],actor=request.user)
        audit(org,request.user,"payout.expense_allocated",c.pk,{"expense":e.pk,"landlord":l.pk,"amount":e.amount})
    return Response(charge_data(c),status=201)

def statement_events(b,l,a,z):
    rows=[]
    def add(at,label,reference,detail,g=0,c=0,d=0,p=0):
        if at and a<=timezone.localdate(at)<=z:
            rows.append({"event_at":at,"label":label,"reference":reference,"detail":detail,"gross":g,"commission":c,"charges":d,"paid":p,"net":g-c-d-p})
    ss=Share.objects.filter(branch=b,landlord=l,event_at__date__range=(a,z)).select_related("operation__due","operation__lease__property")
    pp=Payout.objects.filter(branch=b,landlord=l).filter(Q(paid_at__date__range=(a,z))|Q(state="void",decided_at__date__range=(a,z)))
    cc=Charge.objects.filter(expense__branch=b,landlord=l).filter(Q(event_at__date__range=(a,z))|Q(voided_at__date__range=(a,z))).select_related("expense")
    if ss.count()+2*pp.count()+2*cc.count()>10000: raise ValidationError("Réduisez la période du relevé (10 000 lignes maximum).")
    for s in ss:
        add(s.event_at,("Correction — " if s.leg==2 else "")+("Loyer" if s.operation.kind=="rent" else "Avance imputée"),str(s.operation.reference),f"{s.operation.lease.property.name} · {s.operation.due.period:%m/%Y} · {s.commission_value} {'%' if s.commission_kind=='percent' else 'FCFA/mois'}",s.gross,s.commission)
    for p in pp:
        add(p.paid_at,"Reversement",str(p.reference),p.note,p=p.amount)
        if p.state=="void": add(p.decided_at,"Correction reversement",str(p.reference),p.decision_reason,p=-p.amount)
    for c in cc:
        add(c.event_at,"Dépense imputée",str(c.expense.reference),c.note,d=c.expense.amount)
        if c.voided_at: add(c.voided_at,"Correction dépense",str(c.expense.reference),c.void_reason,d=-c.expense.amount)
    return sorted(rows,key=lambda r:(r["event_at"],r["reference"],r["label"]))

@never_cache
@api_view(["GET"])
@transaction.atomic
def statement(request,org_id,branch_id,landlord_id):
    org,m,_=access(request,org_id,lock=True);b=branch_for(org,m,branch_id);l=landlord_for(org,b,landlord_id);a,z=range_for(request)
    rows=statement_events(b,l,a,z)
    bs=Branch.objects.filter(pk=b.pk);ls=Client.objects.filter(pk=l.pk)
    def net(d): return d["gross"]-d["commission"]-d["charges"]-d["paid"]
    opening=net(period_totals(bs,ls,date(1900,1,1),a-timedelta(days=1))) if a>date(1900,1,1) else 0
    closing=opening+sum(r["net"] for r in rows)
    if request.query_params.get("export") in ("xlsx","print"):
        _,_,codes=access(request,org_id,"report.financial")
        paper=request.query_params.get("paper","landscape")
        if paper not in ("portrait","landscape"): raise ValidationError("Orientation invalide.")
        audit(org,request.user,"payout.statement_exported",l.pk,{"branch":b.pk,"start":str(a),"end":str(z)})
        return statement_report(org.name,b.name,name(l),a,z,rows,request.query_params["export"],paper,opening,closing)
    response=paginate(request,list(reversed(rows)))
    response.data.update(opening=opening,closing=closing)
    return response

@never_cache
@api_view(["GET"])
def receipt(request,org_id,payout_id):
    org,m,_=access(request,org_id,"report.financial");p=find_payout(org,m,payout_id)
    if p.state not in ("paid","void"): raise NotFound()
    audit(org,request.user,"payout.receipt_printed",p.pk)
    return payout_receipt(org.name,p,name(p.landlord))
