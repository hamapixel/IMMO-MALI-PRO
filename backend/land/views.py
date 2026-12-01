import hashlib
from datetime import date,timedelta
from django.db import IntegrityError,transaction
from django.db.models import Q,Count,Sum
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound,PermissionDenied,ValidationError
from rest_framework.response import Response
from accounts.security import rate_allowed
from organizations.services import audit,permission_codes
from properties.views import checked,founder,page,parse
from properties.models import Branch
from clients.models import Client
from clients.views import name as client_name,client_queryset
from clients.services import ensure_capacity
from .models import Development,Series,Parcel,Reservation,LandDocument
from .exports import inventory_report,reservation_report

class DevelopmentInput(serializers.Serializer):
    branch_id=serializers.IntegerField(min_value=1)
    name=serializers.CharField(max_length=150)
    region=serializers.CharField(max_length=100)
    city=serializers.CharField(max_length=100)
    district=serializers.CharField(max_length=100,allow_blank=True,default="")
    description=serializers.CharField(max_length=3000,allow_blank=True,default="")

class SeriesInput(serializers.Serializer):
    code=serializers.CharField(max_length=60)
    name=serializers.CharField(max_length=150,allow_blank=True,default="")

class ParcelInput(serializers.Serializer):
    branch_id=serializers.IntegerField(min_value=1)
    series_id=serializers.IntegerField(min_value=1,allow_null=True,required=False)
    seller_id=serializers.IntegerField(min_value=1,allow_null=True,required=False)
    code=serializers.CharField(max_length=80)
    name=serializers.CharField(max_length=150)
    area_m2=serializers.IntegerField(min_value=1,max_value=100000000)
    price_xof=serializers.IntegerField(min_value=1,max_value=10**12)
    region=serializers.CharField(max_length=100)
    city=serializers.CharField(max_length=100)
    district=serializers.CharField(max_length=100,allow_blank=True,default="")
    latitude=serializers.DecimalField(max_digits=9,decimal_places=6,min_value=-90,max_value=90,allow_null=True,required=False)
    longitude=serializers.DecimalField(max_digits=9,decimal_places=6,min_value=-180,max_value=180,allow_null=True,required=False)
    title_kind=serializers.CharField(max_length=80,allow_blank=True,default="")
    title_reference=serializers.CharField(max_length=150,allow_blank=True,default="")
    authorization_reference=serializers.CharField(max_length=150,allow_blank=True,default="")
    description=serializers.CharField(max_length=3000,allow_blank=True,default="")

class StatusInput(serializers.Serializer):
    status=serializers.ChoiceField(choices=["available","blocked","disputed"])
    reason=serializers.CharField(max_length=500)

class ReserveInput(serializers.Serializer):
    buyer_id=serializers.IntegerField(min_value=1)
    request_key=serializers.UUIDField()
    expires_on=serializers.DateField()
    note=serializers.CharField(max_length=500,allow_blank=True,default="")

class ReleaseInput(serializers.Serializer):
    action=serializers.ChoiceField(choices=["release","expire"])
    reason=serializers.CharField(max_length=500)

def access(request,org_id,code="land.view",lock=False):
    org,m=checked(request,org_id,code,lock=lock)
    if "land.view" not in permission_codes(m): raise PermissionDenied()
    return org,m

def branches(org,m,active=False):
    qs=Branch.objects.filter(organization=org)
    if not founder(org,m): qs=qs.filter(members=m)
    return qs.filter(active=True) if active else qs

def branch_for(org,m,pk,active=True):
    b=branches(org,m,active).filter(pk=pk).first()
    if not b: raise NotFound()
    return b

def selected(request,org,m):
    bs=branches(org,m)
    branch=request.query_params.get("branch","")
    if branch:
        try: bid=int(branch)
        except ValueError: raise ValidationError("Agence invalide.")
        bs=bs.filter(pk=branch_for(org,m,bid,False).pk)
    return bs

def developments_for(org,m):
    return Development.objects.filter(organization=org,branch__in=branches(org,m))

def find_development(org,m,pk,active=False):
    d=developments_for(org,m).filter(pk=pk).select_related("branch").first()
    if not d: raise NotFound()
    if active and not d.branch.active: raise ValidationError("Agence inactive.")
    return d

def parcels_for(org,m):
    return Parcel.objects.filter(organization=org,branch__in=branches(org,m))

def find_parcel(org,m,pk):
    p=parcels_for(org,m).filter(pk=pk).select_related("branch","series__development","seller").first()
    if not p: raise NotFound()
    return p

def person_for(org,m,role,pk):
    c=client_queryset(org,m,"is_"+role).filter(pk=pk,active=True).first()
    if not c: raise NotFound()
    return c

def dev_data(d):
    return {"id":d.pk,"name":d.name,"branch_id":d.branch_id,"branch":d.branch.name,"region":d.region,"city":d.city,"district":d.district,"description":d.description,"reference":str(d.reference),"series_count":d.series.count(),"lot_count":Parcel.objects.filter(series__development=d).count()}

def series_data(s):
    return {"id":s.pk,"code":s.code,"name":s.name,"development":s.development.name,"development_id":s.development_id,"branch_id":s.development.branch_id,"lot_count":s.parcels.count()}

def reservation_data(r):
    snap=r.snapshot
    return {"id":r.pk,"parcel_id":r.parcel_id,"parcel":snap.get("parcel",r.parcel.name),"code":snap.get("code",r.parcel.code),"branch":snap.get("branch",r.parcel.branch.name),"buyer_id":r.buyer_id,"buyer":snap.get("buyer",client_name(r.buyer)),"reference":str(r.reference),"price_xof":r.price_xof,"expires_on":r.expires_on,"state":r.state,"overdue":r.state=="active" and r.expires_on<timezone.localdate(),"note":r.note,"created_at":r.created_at,"closed_at":r.closed_at,"closed_reason":r.closed_reason}

def parcel_data(p):
    return {"id":p.pk,"reference":str(p.reference),"code":p.code,"name":p.name,"branch_id":p.branch_id,"branch":p.branch.name,"series_id":p.series_id,"series":p.series.code if p.series_id else "","development":p.series.development.name if p.series_id else "","seller_id":p.seller_id,"seller":client_name(p.seller) if p.seller_id else "","area_m2":p.area_m2,"price_xof":p.price_xof,"region":p.region,"city":p.city,"district":p.district,"latitude":str(p.latitude) if p.latitude is not None else None,"longitude":str(p.longitude) if p.longitude is not None else None,"title_kind":p.title_kind,"title_reference":p.title_reference,"authorization_reference":p.authorization_reference,"description":p.description,"status":p.status,"branch_active":p.branch.active}

def filtered(request,org,m):
    qs=parcels_for(org,m).filter(branch__in=selected(request,org,m))
    q=request.query_params.get("q","").strip()[:100]
    if q: qs=qs.filter(Q(code__icontains=q)|Q(name__icontains=q)|Q(city__icontains=q)|Q(district__icontains=q)|Q(title_reference__icontains=q)|Q(series__code__icontains=q)|Q(series__development__name__icontains=q))
    state=request.query_params.get("status","")
    if state:
        if state not in dict(Parcel._meta.get_field("status").choices): raise ValidationError("Statut invalide.")
        qs=qs.filter(status=state)
    kind=request.query_params.get("kind","")
    if kind:
        if kind not in ("parcel","lot"): raise ValidationError("Type invalide.")
        qs=qs.filter(series__isnull=kind=="parcel")
    return qs

@never_cache
@api_view(["GET"])
def overview(request,org_id):
    org,m=access(request,org_id);bs=selected(request,org,m)
    qs=parcels_for(org,m).filter(branch__in=bs)
    counts={x["status"]:x["n"] for x in qs.values("status").annotate(n=Count("id"))}
    return Response({"total":sum(counts.values()),"counts":counts,"lots":qs.filter(series__isnull=False).count(),"parcels":qs.filter(series__isnull=True).count(),"area_m2":qs.aggregate(n=Sum("area_m2"))["n"] or 0,"developments":developments_for(org,m).filter(branch__in=bs).count(),"expired":Reservation.objects.filter(parcel__in=qs,state="active",expires_on__lt=timezone.localdate()).count(),"branches":[{"id":b.pk,"name":b.name,"active":b.active} for b in branches(org,m).order_by("-is_main","name")]})

@never_cache
@api_view(["GET","POST"])
def developments(request,org_id):
    if request.method=="GET":
        org,m=access(request,org_id);qs=developments_for(org,m).filter(branch__in=selected(request,org,m)).select_related("branch")
        q=request.query_params.get("q","").strip()[:100]
        if q: qs=qs.filter(Q(name__icontains=q)|Q(city__icontains=q)|Q(district__icontains=q))
        return page(request,qs.order_by("name","id"),dev_data)
    d=parse(DevelopmentInput,request)
    with transaction.atomic():
        org,m=access(request,org_id,"land.manage",True);b=branch_for(org,m,d.pop("branch_id"))
        try:
            with transaction.atomic(): obj=Development.objects.create(organization=org,branch=b,**d)
        except IntegrityError: raise ValidationError("Ce lotissement existe déjà dans cette agence.")
        audit(org,request.user,"land.development_created",obj.pk)
    return Response(dev_data(obj),status=201)

@never_cache
@api_view(["GET","POST"])
def series(request,org_id,development_id):
    if request.method=="GET":
        org,m=access(request,org_id);d=find_development(org,m,development_id)
        return page(request,d.series.select_related("development").order_by("code","id"),series_data)
    d=parse(SeriesInput,request)
    with transaction.atomic():
        org,m=access(request,org_id,"land.manage",True);dev=find_development(org,m,development_id,True)
        try:
            with transaction.atomic(): obj=Series.objects.create(development=dev,code=d["code"].upper(),name=d["name"])
        except IntegrityError: raise ValidationError("Cette série existe déjà.")
        audit(org,request.user,"land.series_created",obj.pk,{"development":dev.pk})
    return Response(series_data(obj),status=201)

@never_cache
@api_view(["GET"])
def series_choices(request,org_id):
    org,m=access(request,org_id)
    qs=Series.objects.filter(development__in=developments_for(org,m).filter(branch__in=selected(request,org,m),branch__active=True)).select_related("development")
    q=request.query_params.get("q","").strip()[:100]
    if q: qs=qs.filter(Q(code__icontains=q)|Q(name__icontains=q)|Q(development__name__icontains=q))
    return page(request,qs.order_by("development__name","code","id"),series_data)

def apply_parcel(org,m,p,d):
    bid=d.pop("branch_id",p.branch_id)
    b=branch_for(org,m,bid)
    sid=d.pop("series_id",p.series_id)
    seller_id=d.pop("seller_id",p.seller_id)
    if p.pk and (bid!=p.branch_id or sid!=p.series_id):
        if not founder(org,m): raise PermissionDenied("Seul le directeur peut déplacer une parcelle.")
        if p.reservations.exists(): raise ValidationError("L’agence et la série sont protégées par l’historique de réservation.")
        if bool(sid)!=bool(p.series_id): ensure_capacity(org,"max_lots" if sid else "max_parcels")
    series=None
    if sid:
        series=Series.objects.filter(pk=sid,development__organization=org,development__branch=b).first()
        if not series: raise ValidationError("Série hors de l’agence choisie.")
    seller=person_for(org,m,"seller",seller_id) if seller_id else None
    if p.pk and p.reservations.exists() and seller_id!=p.seller_id:
        raise ValidationError("Vendeur protégé par l’historique de réservation.")
    if org.kind=="agency" and (not seller or not d.get("authorization_reference",p.authorization_reference)):
        raise ValidationError("Une agence doit renseigner le vendeur et la référence de son autorisation de commercialisation.")
    p.branch=b;p.series=series;p.seller=seller
    for k,val in d.items(): setattr(p,k,val.upper() if k=="code" else val)
    if (p.latitude is None)!=(p.longitude is None): raise ValidationError("Renseignez les deux coordonnées GPS.")
    if not p.pk: ensure_capacity(org,"max_lots" if series else "max_parcels")
    try:
        with transaction.atomic(): p.save()
    except IntegrityError: raise ValidationError("Référence de parcelle déjà utilisée.")

@never_cache
@api_view(["GET","POST"])
def parcels(request,org_id):
    if request.method=="GET":
        org,m=access(request,org_id);qs=filtered(request,org,m).select_related("branch","series__development","seller")
        return page(request,qs.order_by("-created_at","id"),parcel_data)
    d=parse(ParcelInput,request)
    with transaction.atomic():
        org,m=access(request,org_id,"land.manage",True)
        p=Parcel(organization=org);apply_parcel(org,m,p,d)
        audit(org,request.user,"land.parcel_created",p.pk,{"branch":p.branch_id})
    return Response(parcel_data(p),status=201)

@never_cache
@api_view(["GET","PATCH"])
def detail(request,org_id,parcel_id):
    if request.method=="GET":
        org,m=access(request,org_id);return Response(parcel_data(find_parcel(org,m,parcel_id)))
    d=parse(ParcelInput,request,True)
    with transaction.atomic():
        org,m=access(request,org_id,"land.manage",True);p=find_parcel(org,m,parcel_id)
        if p.status in ("reserved","selling","sold"): raise ValidationError("Parcelle protégée par une réservation ou une vente.")
        apply_parcel(org,m,p,d);audit(org,request.user,"land.parcel_updated",p.pk)
    return Response(parcel_data(p))

@never_cache
@api_view(["POST"])
def change_status(request,org_id,parcel_id):
    d=parse(StatusInput,request)
    with transaction.atomic():
        org,m=access(request,org_id,"land.manage",True);p=find_parcel(org,m,parcel_id)
        if not p.branch.active or p.status in ("reserved","selling","sold") or p.reservations.filter(state="active").exists():
            raise ValidationError("La parcelle ne peut pas changer de statut.")
        if p.status!=d["status"]:
            old=p.status;p.status=d["status"];p.save(update_fields=["status"])
            audit(org,request.user,"land.status_changed",p.pk,{"from":old,"to":p.status,"reason":d["reason"]})
    return Response(parcel_data(p))

@never_cache
@api_view(["GET"])
def reservations(request,org_id):
    org,m=access(request,org_id);bs=selected(request,org,m)
    qs=Reservation.objects.filter(parcel__organization=org,parcel__branch__in=bs).select_related("parcel__branch","buyer")
    q=request.query_params.get("q","").strip()[:100]
    if q: qs=qs.filter(Q(parcel__code__icontains=q)|Q(parcel__name__icontains=q)|Q(buyer__first_name__icontains=q)|Q(buyer__last_name__icontains=q)|Q(buyer__company_name__icontains=q)|Q(reference__icontains=q)|Q(snapshot__parcel__icontains=q)|Q(snapshot__code__icontains=q)|Q(snapshot__buyer__icontains=q))
    state=request.query_params.get("state","")
    if state=="overdue": qs=qs.filter(state="active",expires_on__lt=timezone.localdate())
    elif state:
        if state not in ("active","released","expired","converted"): raise ValidationError("Statut invalide.")
        qs=qs.filter(state=state)
    return page(request,qs.order_by("-created_at","-id"),reservation_data)

@never_cache
@api_view(["POST"])
def reserve(request,org_id,parcel_id):
    d=parse(ReserveInput,request)
    with transaction.atomic():
        org,m=access(request,org_id,"land.reserve",True);p=find_parcel(org,m,parcel_id)
        old=Reservation.objects.filter(parcel=p,request_key=d["request_key"]).first()
        if old:
            if any(getattr(old,k)!=d[k] for k in ("buyer_id","expires_on","note")): raise ValidationError("Clé de réservation déjà utilisée.")
            return Response(reservation_data(old))
        if not p.branch.active or p.status!="available" or p.reservations.filter(state="active").exists():
            raise ValidationError("Parcelle non disponible.")
        if p.seller_id and (not p.seller.active or not p.seller.is_seller): raise ValidationError("Vendeur inactif.")
        if org.kind=="agency" and (not p.seller_id or not p.authorization_reference): raise ValidationError("Autorisation de commercialisation requise.")
        buyer=person_for(org,m,"buyer",d["buyer_id"])
        if buyer.pk==p.seller_id: raise ValidationError("L’acheteur et le vendeur doivent être distincts.")
        today=timezone.localdate()
        if not today<=d["expires_on"]<=today+timedelta(days=365): raise ValidationError("Date limite entre aujourd’hui et un an.")
        try:
            with transaction.atomic(): r=Reservation.objects.create(parcel=p,price_xof=p.price_xof,actor=request.user,snapshot={"parcel":p.name,"code":p.code,"branch":p.branch.name,"buyer":client_name(buyer),"seller":client_name(p.seller) if p.seller_id else "","area_m2":p.area_m2,"title_reference":p.title_reference,"authorization_reference":p.authorization_reference},**d)
        except IntegrityError: raise ValidationError("Réservation déjà enregistrée ou parcelle non disponible.")
        p.status="reserved";p.save(update_fields=["status"])
        audit(org,request.user,"land.reserved",r.pk,{"parcel":p.pk,"buyer":buyer.pk})
    return Response(reservation_data(r),status=201)

def find_reservation(org,m,pk):
    r=Reservation.objects.filter(parcel__in=parcels_for(org,m),pk=pk).select_related("parcel__branch","buyer").first()
    if not r: raise NotFound()
    return r

@never_cache
@api_view(["POST"])
def release(request,org_id,reservation_id):
    d=parse(ReleaseInput,request)
    with transaction.atomic():
        org,m=access(request,org_id,"land.reserve",True);r=find_reservation(org,m,reservation_id);p=r.parcel
        if r.state!="active" or p.status!="reserved": raise ValidationError("Réservation déjà terminée ou incohérente.")
        if d["action"]=="expire" and r.expires_on>=timezone.localdate(): raise ValidationError("La date limite n’est pas dépassée.")
        r.state="expired" if d["action"]=="expire" else "released";r.closed_by=request.user;r.closed_at=timezone.now();r.closed_reason=d["reason"]
        r.save(update_fields=["state","closed_by","closed_at","closed_reason"])
        p.status="available";p.save(update_fields=["status"])
        audit(org,request.user,"land.reservation_"+r.state,r.pk,{"parcel":p.pk,"reason":d["reason"]})
    return Response(reservation_data(r))

def doc_data(d): return {"id":d.pk,"label":d.label,"size":d.size,"created_at":d.created_at}

@never_cache
@api_view(["GET","POST"])
def documents(request,org_id,parcel_id):
    if request.method=="GET":
        org,m=access(request,org_id)
        if not founder(org,m): raise PermissionDenied("Documents privés réservés au directeur.")
        p=find_parcel(org,m,parcel_id)
        return Response([doc_data(x) for x in p.documents.defer("data").order_by("id")])
    org,m=access(request,org_id,"land.manage")
    if not founder(org,m): raise PermissionDenied()
    find_parcel(org,m,parcel_id)
    if not rate_allowed(request,"land-document",str(request.user.pk),limit=40,window=3600): return Response({"detail":"Trop de tentatives."},status=429)
    f=request.FILES.get("file");label=request.data.get("label")
    limit=2*1024*1024
    if not f or not 5<=f.size<=limit or not isinstance(label,str) or not 1<=len(label.strip())<=100: raise ValidationError("PDF de 2 Mio maximum et libellé obligatoire.")
    raw=f.read(limit+1)
    if len(raw)>limit or not raw.startswith(b"%PDF-"): raise ValidationError("Format PDF obligatoire.")
    digest=hashlib.sha256(raw).hexdigest()
    with transaction.atomic():
        org,m=access(request,org_id,"land.manage",True)
        if not founder(org,m): raise PermissionDenied()
        p=find_parcel(org,m,parcel_id);ensure_capacity(org,"max_documents")
        if p.documents.count()>=6 or p.documents.filter(sha256=digest).exists(): raise ValidationError("Document déjà présent ou limite de six documents atteinte.")
        d=LandDocument.objects.create(parcel=p,label=label.strip(),data=raw,size=len(raw),sha256=digest)
        audit(org,request.user,"land.document_added",d.pk,{"parcel":p.pk})
    return Response(doc_data(d),status=201)

@never_cache
@api_view(["GET"])
def document(request,org_id,parcel_id,document_id):
    org,m=access(request,org_id)
    if not founder(org,m): raise PermissionDenied()
    p=find_parcel(org,m,parcel_id);d=p.documents.filter(pk=document_id).first()
    if not d: raise NotFound()
    audit(org,request.user,"land.document_downloaded",d.pk,{"parcel":p.pk})
    r=HttpResponse(bytes(d.data),content_type="application/pdf")
    r["Content-Disposition"]=f'attachment; filename="document-foncier-{d.pk}.pdf"'
    r["X-Content-Type-Options"]="nosniff";r["Content-Security-Policy"]="sandbox; default-src 'none'"
    return r

@never_cache
@api_view(["GET"])
@transaction.atomic
def report(request,org_id):
    org,m=access(request,org_id,"report.financial",True)
    qs=filtered(request,org,m).select_related("branch","series__development","seller").order_by("code","id")
    if qs.count()>10000: raise ValidationError("Réduisez le filtre (10 000 lignes maximum).")
    paper=request.query_params.get("paper","landscape")
    if paper not in ("portrait","landscape"): raise ValidationError("Orientation invalide.")
    audit(org,request.user,"land.inventory_exported",org.pk)
    return inventory_report(org.name,[parcel_data(p) for p in qs],request.query_params.get("export","print"),paper)

@never_cache
@api_view(["GET"])
def receipt(request,org_id,reservation_id):
    org,m=access(request,org_id);r=find_reservation(org,m,reservation_id)
    audit(org,request.user,"land.reservation_printed",r.pk)
    return reservation_report(org.name,reservation_data(r))
