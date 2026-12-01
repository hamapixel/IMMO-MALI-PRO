from django.db import transaction,IntegrityError
from django.db.models import Q
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound,PermissionDenied,ValidationError
from rest_framework.response import Response
from organizations.services import audit,permission_codes
from properties.views import checked,founder,visible,page,parse
from properties.models import Property,Unit
from clients.views import name as client_name,client_queryset
from clients.services import ensure_capacity
from leases.models import Lease
from land.models import Parcel,Reservation
from land.views import branches,selected,person_for
from cashbook.models import METHODS
from .models import Sale,Installment,Operation
from .services import totals,commission,schedule,payment_schedule,post,reverse
from .exports import contract_report,receipt_report,sales_report

class SaleInput(serializers.Serializer):
    request_key=serializers.UUIDField()
    parcel_id=serializers.IntegerField(min_value=1,required=False,allow_null=True)
    property_id=serializers.IntegerField(min_value=1,required=False,allow_null=True)
    unit_id=serializers.IntegerField(min_value=1,required=False,allow_null=True)
    reservation_id=serializers.IntegerField(min_value=1,required=False,allow_null=True)
    buyer_id=serializers.IntegerField(min_value=1)
    seller_id=serializers.IntegerField(min_value=1,required=False,allow_null=True)
    price_xof=serializers.IntegerField(min_value=1,max_value=10**12)
    deposit=serializers.IntegerField(min_value=0,max_value=10**12)
    count=serializers.IntegerField(min_value=0,max_value=120)
    first_due=serializers.DateField()
    commission_kind=serializers.ChoiceField(choices=["percent","fixed"])
    commission_value=serializers.DecimalField(max_digits=14,decimal_places=2,min_value=0)
    authorization_reference=serializers.CharField(max_length=150,allow_blank=True,default="")
    terms=serializers.CharField(max_length=10000,allow_blank=True,default="")
    confirmed=serializers.BooleanField()

class OperationInput(serializers.Serializer):
    request_key=serializers.UUIDField()
    amount=serializers.IntegerField(min_value=1,max_value=10**12)
    method=serializers.ChoiceField(choices=METHODS)
    note=serializers.CharField(max_length=500,allow_blank=True,default="")
    external_reference=serializers.CharField(max_length=100,allow_blank=True,default="")
    confirmed=serializers.BooleanField()

class DecisionInput(serializers.Serializer):
    reason=serializers.CharField(max_length=500)
    confirmed=serializers.BooleanField()
    formalities_reference=serializers.CharField(max_length=150,allow_blank=True,default="")

def access(request,org_id,code="land.view",lock=False,finance=False):
    org,m=checked(request,org_id,code,lock=lock)
    codes=permission_codes(m)
    if "land.view" not in codes or (finance and "cash.view" not in codes): raise PermissionDenied()
    return org,m

def scoped(org,m):
    qs=Sale.objects.filter(organization=org,branch__in=branches(org,m))
    if not founder(org,m):
        qs=qs.filter(Q(property__isnull=True)|Q(property__members=m)).distinct()
    return qs

def find(org,m,pk):
    s=scoped(org,m).filter(pk=pk).select_related("branch","parcel","property","unit","buyer","seller").first()
    if not s: raise NotFound()
    return s

def sale_data(s,detail=False):
    d={"id":s.pk,"reference":str(s.reference),"branch":s.branch.name,"branch_id":s.branch_id,"state":s.state,"asset":s.snapshot["asset"],"asset_reference":s.snapshot["asset_reference"],"buyer":s.snapshot["buyer"],"seller":s.snapshot["seller"],"price_xof":s.price_xof,"commission_kind":s.commission_kind,"commission_value":str(s.commission_value),"created_at":s.created_at,"closed_at":s.closed_at,"closed_reason":s.closed_reason,"formalities_reference":s.formalities_reference,"has_seller":bool(s.seller_id),**totals(s)}
    if detail:
        d.update(installments=schedule(s,d["paid"]),terms=s.terms,authorization_reference=s.authorization_reference,snapshot=s.snapshot)
    return d

def op_data(o):
    return {"id":o.pk,"reference":str(o.reference),"kind":o.kind,"method":o.method,"amount":o.amount,"note":o.note,"external_reference":o.external_reference,"created_at":o.created_at,"actor":o.actor.display_name or o.actor.username,"voided_at":o.voided_at,"void_reason":o.void_reason}

def filtered(request,org,m):
    qs=scoped(org,m).filter(branch__in=selected(request,org,m))
    q=request.query_params.get("q","").strip()[:100]
    if q: qs=qs.filter(Q(reference__icontains=q)|Q(snapshot__asset__icontains=q)|Q(snapshot__buyer__icontains=q)|Q(snapshot__seller__icontains=q)|Q(snapshot__asset_reference__icontains=q))
    state=request.query_params.get("state","")
    if state:
        if state not in ("active","completed","cancelled"): raise ValidationError("Statut invalide.")
        qs=qs.filter(state=state)
    return qs

def require_confirm(d):
    if not d["confirmed"]: raise ValidationError("Confirmation explicite requise.")

def eligible_properties(org,m):
    if "property.view" not in permission_codes(m): return Property.objects.none()
    return visible(org,m).filter(branch__in=branches(org,m,True))

@never_cache
@api_view(["GET"])
def choices(request,org_id,kind):
    org,m=access(request,org_id,"land.sell")
    bs=selected(request,org,m).filter(active=True)
    q=request.query_params.get("q","").strip()[:100]
    if kind=="parcel":
        qs=Parcel.objects.filter(organization=org,branch__in=bs,status="available")
        if q: qs=qs.filter(Q(code__icontains=q)|Q(name__icontains=q)|Q(city__icontains=q))
        return page(request,qs.order_by("name","pk"),lambda p:{"id":p.pk,"label":p.code+" · "+p.name,"price_xof":p.price_xof,"seller_id":p.seller_id,"seller":client_name(p.seller) if p.seller_id else "","authorization_reference":p.authorization_reference})
    if kind=="reservation":
        qs=Reservation.objects.filter(parcel__organization=org,parcel__branch__in=bs,parcel__status="reserved",state="active",expires_on__gte=timezone.localdate())
        if not founder(org,m): qs=qs.filter(buyer__members=m)
        if q: qs=qs.filter(Q(snapshot__asset__icontains=q)|Q(snapshot__parcel__icontains=q)|Q(snapshot__buyer__icontains=q)|Q(parcel__code__icontains=q))
        return page(request,qs.select_related("parcel__seller","buyer").order_by("-created_at","pk"),lambda r:{"id":r.pk,"parcel_id":r.parcel_id,"label":r.parcel.code+" · "+r.parcel.name+" · "+client_name(r.buyer),"price_xof":r.price_xof,"buyer_id":r.buyer_id,"buyer":client_name(r.buyer),"seller_id":r.parcel.seller_id,"seller":client_name(r.parcel.seller) if r.parcel.seller_id else "","authorization_reference":r.parcel.authorization_reference})
    if kind=="property":
        qs=eligible_properties(org,m).filter(branch__in=bs,container=False,status="available",sale_xof__gt=0)
        if q: qs=qs.filter(Q(name__icontains=q)|Q(city__icontains=q))
        return page(request,qs.order_by("name","pk"),lambda p:{"id":p.pk,"label":p.name+" · "+p.city,"price_xof":p.sale_xof})
    if kind=="unit":
        qs=Unit.objects.filter(property__in=eligible_properties(org,m).filter(branch__in=bs,container=True).exclude(status__in=["maintenance","inactive","sale_locked","sold"]),status="available",sale_xof__gt=0)
        if q: qs=qs.filter(Q(name__icontains=q)|Q(property__name__icontains=q))
        return page(request,qs.select_related("property").order_by("name","pk"),lambda u:{"id":u.pk,"property_id":u.property_id,"label":u.property.name+" · "+u.name,"price_xof":u.sale_xof})
    raise NotFound()

@never_cache
@api_view(["GET","POST"])
def sales(request,org_id):
    if request.method=="GET":
        with transaction.atomic():
            org,m=access(request,org_id,lock=True)
            return page(request,filtered(request,org,m).select_related("branch","buyer","seller").order_by("-created_at","-pk"),sale_data)
    d=parse(SaleInput,request);require_confirm(d)
    with transaction.atomic():
        org,m=access(request,org_id,"land.sell",True)
        payload={k:str(v) if k in ("request_key","first_due","commission_value") else v for k,v in d.items()}
        old=scoped(org,m).filter(request_key=d["request_key"]).first()
        if old:
            if old.snapshot.get("request")!=payload: raise ValidationError("Clé de vente déjà utilisée.")
            return Response(sale_data(old,True))
        ensure_capacity(org,"max_contracts")
        parcel_id=d.get("parcel_id");property_id=d.get("property_id");unit_id=d.get("unit_id");reservation_id=d.get("reservation_id")
        if bool(parcel_id)==bool(property_id) or (unit_id and not property_id) or (reservation_id and not parcel_id): raise ValidationError("Choisissez un seul bien.")
        buyer=person_for(org,m,"buyer",d["buyer_id"]);seller=None;p=None;u=None;l=None;r=None
        if parcel_id:
            l=Parcel.objects.filter(organization=org,branch__in=branches(org,m,True),pk=parcel_id).select_related("seller","branch").first()
            if not l: raise NotFound()
            b=l.branch
            if reservation_id:
                r=Reservation.objects.filter(pk=reservation_id,parcel=l,buyer=buyer,state="active",expires_on__gte=timezone.localdate()).first()
                if not r or l.status!="reserved" or d["price_xof"]!=r.price_xof: raise ValidationError("Réservation invalide, expirée ou prix différent.")
            elif l.status!="available" or l.reservations.filter(state="active").exists(): raise ValidationError("Parcelle indisponible.")
            if l.seller_id:
                seller=person_for(org,m,"seller",l.seller_id)
            if d.get("seller_id")!=l.seller_id or d["authorization_reference"]!=l.authorization_reference: raise ValidationError("Vendeur et autorisation doivent correspondre au dossier foncier.")
            asset=l.code+" · "+l.name;asset_ref=str(l.reference)
        else:
            p=eligible_properties(org,m).filter(pk=property_id).first()
            if not p: raise NotFound()
            b=p.branch
            if p.container!=bool(unit_id): raise ValidationError("Sélectionnez une unité autonome dans un ensemble.")
            if unit_id:
                u=p.units.filter(pk=unit_id).first()
                if not u or p.status in ("maintenance","inactive","sale_locked","sold"): raise ValidationError("Ensemble ou logement indisponible.")
            target=u or p
            if target.status!="available" or target.sale_xof<=0: raise ValidationError("Bien non disponible à la vente.")
            active=Lease.objects.filter(organization=org,property=p,status="active")
            if (active.filter(Q(unit__isnull=True)|Q(unit=u)).exists() if u else active.exists()): raise ValidationError("Un bail actif interdit cette vente.")
            existing=Sale.objects.filter(organization=org,property=p,state__in=["active","completed"])
            if (existing.filter(Q(unit__isnull=True)|Q(unit=u)).exists() if u else existing.exists()): raise ValidationError("Ce bien possède déjà une vente.")
            if d.get("seller_id"): seller=person_for(org,m,"seller",d["seller_id"])
            if p.ownerships.count()>1: raise ValidationError("Copropriété : traitement individuel des quotes-parts non pris en charge.")
            if not u and p.ownerships.filter(mandates__status="active").exists(): raise ValidationError("Terminez le mandat de location actif avant cette vente.")
            if p.ownerships.exists() and (not seller or not p.ownerships.filter(client=seller).exists()): raise ValidationError("Le vendeur doit correspondre au propriétaire déclaré du bien.")
            asset=p.name+(" · "+u.name if u else "");asset_ref=str(target.reference)
        if seller and seller.pk==buyer.pk: raise ValidationError("Acheteur et vendeur distincts.")
        if org.kind=="agency" and (not seller or not d["authorization_reference"]): raise ValidationError("Vendeur et autorisation de commercialisation obligatoires.")
        if org.kind=="owner" and (seller or d["commission_value"]): raise ValidationError("Une vente directe ne prévoit pas de reversement ni de commission d’agence.")
        fee=d["commission_value"]
        if d["commission_kind"]=="percent" and fee>100 or d["commission_kind"]=="fixed" and (fee>d["price_xof"] or fee!=int(fee)): raise ValidationError("Commission invalide.")
        rows=payment_schedule(d["price_xof"],d["deposit"],d["count"],d["first_due"],timezone.localdate())
        snapshot={"asset":asset,"asset_reference":asset_ref,"buyer":client_name(buyer),"buyer_reference":str(buyer.reference),"seller":client_name(seller) if seller else org.name,"seller_reference":str(seller.reference) if seller else str(org.pk),"branch":b.name,"organization":org.name,"request":payload}
        try:
            with transaction.atomic():
                s=Sale.objects.create(organization=org,branch=b,parcel=l,property=p,unit=u,reservation=r,buyer=buyer,seller=seller,request_key=d["request_key"],price_xof=d["price_xof"],commission_kind=d["commission_kind"],commission_value=fee,authorization_reference=d["authorization_reference"],terms=d["terms"],snapshot=snapshot,actor=request.user)
                Installment.objects.bulk_create([Installment(sale=s,number=i+1,due_on=due,amount=amount) for i,(due,amount) in enumerate(rows)])
        except IntegrityError: raise ValidationError("Une vente existe déjà pour ce bien ou cette référence.")
        if r:
            r.state="converted";r.closed_by=request.user;r.closed_at=timezone.now();r.closed_reason="Conversion en contrat de vente";r.save(update_fields=["state","closed_by","closed_at","closed_reason"])
            audit(org,request.user,"land.reservation_converted",r.pk,{"sale":s.pk})
        target=l or u or p;target.status="selling" if l else "sale_locked";target.save(update_fields=["status"])
        audit(org,request.user,"sale.created",s.pk,{"asset":asset_ref,"price":s.price_xof})
    return Response(sale_data(s,True),status=201)

@never_cache
@api_view(["GET"])
def detail(request,org_id,sale_id):
    with transaction.atomic():
        org,m=access(request,org_id,lock=True);return Response(sale_data(find(org,m,sale_id),True))

@never_cache
@api_view(["GET"])
@transaction.atomic
def overview(request,org_id):
    org,m=access(request,org_id,lock=True)
    qs=filtered(request,org,m).exclude(state="cancelled")
    result={"count":qs.count(),"contracted":0,"paid":0,"remaining":0,"late":0,"commission":0,"seller_remaining":0,"remitted":0,"branches":[{"id":b.pk,"name":b.name,"active":b.active} for b in branches(org,m).order_by("-is_main","name")]}
    for s in qs.prefetch_related("installments","operations").iterator(chunk_size=250):
        t=totals(s);result["contracted"]+=s.price_xof
        for k in ("paid","remaining","commission","seller_remaining","remitted"): result[k]+=t[k]
        result["late"]+=sum(i["remaining"] for i in schedule(s,t["paid"]) if i["late"])
    return Response(result)

@never_cache
@api_view(["GET"])
def operations(request,org_id,sale_id):
    org,m=access(request,org_id)
    s=find(org,m,sale_id)
    return page(request,s.operations.select_related("actor").order_by("-created_at","-pk"),op_data)

@never_cache
@api_view(["POST"])
def operate(request,org_id,sale_id,kind):
    if kind not in ("payment","remit"): raise NotFound()
    d=parse(OperationInput,request);require_confirm(d)
    with transaction.atomic():
        org,m=access(request,org_id,"land.collect" if kind=="payment" else "land.remit",True,True)
        if kind=="remit" and "cash.manage" not in permission_codes(m): raise PermissionDenied()
        s=find(org,m,sale_id)
        old=s.operations.filter(request_key=d["request_key"]).first()
        if old:
            if old.kind!=kind or any(getattr(old,k)!=d[k] for k in ("amount","method","note","external_reference")): raise ValidationError("Clé d’opération déjà utilisée.")
            return Response(op_data(old))
        t=totals(s)
        if kind=="payment":
            if s.state!="active" or d["amount"]>t["remaining"]: raise ValidationError("Montant supérieur au reste à payer ou vente non active.")
        elif s.state=="cancelled" or not s.seller_id or d["amount"]>t["seller_remaining"]: raise ValidationError("Montant supérieur au solde du vendeur.")
        d.pop("confirmed")
        try:
            with transaction.atomic(): o=Operation.objects.create(sale=s,kind=kind,actor=request.user,**d)
        except IntegrityError: raise ValidationError("Clé d’opération déjà utilisée.")
        post(o);audit(org,request.user,"sale."+kind,o.pk,{"sale":s.pk,"amount":o.amount})
    return Response(op_data(o),status=201)

@never_cache
@api_view(["POST"])
def correct(request,org_id,sale_id,operation_id):
    d=parse(DecisionInput,request);require_confirm(d)
    with transaction.atomic():
        org,m=access(request,org_id,"land.reverse",True,True)
        if "cash.manage" not in permission_codes(m): raise PermissionDenied()
        s=find(org,m,sale_id);o=s.operations.filter(pk=operation_id).first()
        if not o: raise NotFound()
        if o.voided_at or s.state=="cancelled" or (o.kind=="payment" and s.state!="active"): raise ValidationError("Correction interdite pour cette opération.")
        t=totals(s)
        if o.kind=="payment" and s.seller_id:
            remaining=t["paid"]-o.amount
            if remaining-commission(s,remaining)<t["remitted"]: raise ValidationError("Corrigez d’abord les reversements du vendeur.")
        o.voided_at=timezone.now();o.voided_by=request.user;o.void_reason=d["reason"]
        o.save(update_fields=["voided_at","voided_by","void_reason"]);reverse(o)
        audit(org,request.user,"sale.operation_reversed",o.pk,{"sale":s.pk,"reason":d["reason"]})
    return Response(op_data(o))

@never_cache
@api_view(["POST"])
def decision(request,org_id,sale_id,action):
    if action not in ("complete","cancel"): raise NotFound()
    d=parse(DecisionInput,request);require_confirm(d)
    with transaction.atomic():
        org,m=access(request,org_id,"land.sell",True)
        if not founder(org,m): raise PermissionDenied("Validation réservée au directeur.")
        s=find(org,m,sale_id);t=totals(s)
        if s.state!="active": raise ValidationError("Vente déjà clôturée.")
        target=s.parcel or s.unit or s.property
        if target.status!=("selling" if s.parcel_id else "sale_locked"): raise ValidationError("Disponibilité incohérente. Contactez le support.")
        if action=="complete":
            if t["remaining"] or not d["formalities_reference"]: raise ValidationError("Règlement complet et référence des formalités obligatoires.")
            s.state="completed";target.status="sold";s.formalities_reference=d["formalities_reference"]
        else:
            if t["paid"] or t["remitted"]: raise ValidationError("Corrigez tous les paiements et reversements avant annulation.")
            s.state="cancelled";target.status="available"
        target.save(update_fields=["status"])
        s.closed_by=request.user;s.closed_at=timezone.now();s.closed_reason=d["reason"];s.save()
        audit(org,request.user,"sale."+s.state,s.pk,{"reason":d["reason"]})
    return Response(sale_data(s,True))

@never_cache
@api_view(["GET"])
def contract(request,org_id,sale_id):
    with transaction.atomic():
        org,m=access(request,org_id,lock=True);s=find(org,m,sale_id)
        data=sale_data(s,True)
    audit(org,request.user,"sale.contract_printed",s.pk)
    return contract_report(s,data)

@never_cache
@api_view(["GET"])
def receipt(request,org_id,sale_id,operation_id):
    org,m=access(request,org_id);s=find(org,m,sale_id)
    o=s.operations.filter(pk=operation_id).first()
    if not o: raise NotFound()
    paper=request.query_params.get("paper","a5")
    if paper not in ("a4","a5"): raise ValidationError("Format invalide.")
    audit(org,request.user,"sale.receipt_printed",o.pk)
    return receipt_report(s,o,paper)

@never_cache
@api_view(["GET"])
@transaction.atomic
def report(request,org_id):
    org,m=access(request,org_id,"report.financial",True)
    qs=filtered(request,org,m).order_by("-created_at","-pk")
    if qs.count()>10000: raise ValidationError("Réduisez le filtre (10 000 lignes maximum).")
    paper=request.query_params.get("paper","landscape")
    if paper not in ("portrait","landscape"): raise ValidationError("Orientation invalide.")
    audit(org,request.user,"sale.report_exported",org.pk)
    return sales_report(org.name,[sale_data(s) for s in qs],request.query_params.get("export","print"),paper)
