import hashlib
import uuid
from io import BytesIO
from PIL import Image,ImageOps,UnidentifiedImageError
from django.db import transaction,IntegrityError
from django.db.models import Q,Prefetch
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view,permission_classes,authentication_classes
from rest_framework.permissions import AllowAny
from rest_framework.exceptions import NotFound,PermissionDenied,ValidationError
from rest_framework.response import Response
from accounts.security import rate_allowed
from organizations.models import Organization
from organizations.services import audit,permission_codes
from platformops.permissions import PlatformAdmin
from platformops.views import log
from properties.models import Property,Unit
from properties.views import checked,founder,visible,page,parse
from land.models import Parcel
from land.views import branches
from clients.services import ensure_capacity
from .models import Listing,ListingPhoto
from .services import eligible,public_queryset,publication_checks

EDITABLE=("draft","rejected","withdrawn")
MAX_IMAGE=8*1024*1024
KINDS=dict(Property._meta.get_field("kind").choices)
KINDS["parcel"]="Terrain"

class ListingInput(serializers.Serializer):
    request_key=serializers.UUIDField()
    offer=serializers.ChoiceField(choices=["rent","sale"])
    property_id=serializers.IntegerField(min_value=1,allow_null=True,default=None)
    unit_id=serializers.IntegerField(min_value=1,allow_null=True,default=None)
    parcel_id=serializers.IntegerField(min_value=1,allow_null=True,default=None)
    title=serializers.CharField(max_length=150)
    description=serializers.CharField(max_length=3000)
    deposit_xof=serializers.IntegerField(min_value=0,max_value=10**12,default=0)
    advance_xof=serializers.IntegerField(min_value=0,max_value=10**12,default=0)
    fees_xof=serializers.IntegerField(min_value=0,max_value=10**12,default=0)
    bedrooms=serializers.IntegerField(min_value=0,max_value=100,default=0)
    bathrooms=serializers.IntegerField(min_value=0,max_value=100,default=0)
    features=serializers.CharField(max_length=500,allow_blank=True,default="")
    landmark=serializers.CharField(max_length=150,allow_blank=True,default="")
    phone=serializers.RegexField(r"^\+[1-9][0-9]{7,14}$")
    whatsapp=serializers.BooleanField(default=False)
    confirmed=serializers.BooleanField()

class Decision(serializers.Serializer):
    action=serializers.ChoiceField(choices=["submit","withdraw","archive","approve","reject"])
    reason=serializers.CharField(max_length=500,allow_blank=True,default="")
    confirmed=serializers.BooleanField()

def access(request,org_id,code=None,lock=False):
    org,m=checked(request,org_id,code,lock=lock)
    if not permission_codes(m).intersection({"listing.publish","listing.unpublish"}): raise PermissionDenied()
    return org,m

def scope(org,m):
    qs=Listing.objects.filter(organization=org)
    if not founder(org,m):
        qs=qs.filter(branch__in=branches(org,m)).filter(Q(parcel__isnull=False)|Q(property__members=m)).distinct()
    codes=permission_codes(m)
    return qs.filter((Q(parcel__isnull=False) if "land.view" in codes else Q(pk__in=[])) | (Q(property__isnull=False) if "property.view" in codes else Q(pk__in=[])))

def find(qs,**kw):
    o=qs.filter(**kw).first()
    if not o: raise NotFound()
    return o

def related(qs):
    return qs.select_related("organization","branch","property","unit","parcel").prefetch_related(Prefetch("photos",queryset=ListingPhoto.objects.defer("data").order_by("pk")))

def data(o,private=False):
    target=o.parcel or o.unit or o.property
    loc=o.parcel or o.property
    kind="parcel" if o.parcel_id else target.kind
    result={"reference":str(o.reference),"title":o.title,"description":o.description,"offer":o.offer,"kind":kind,"kind_label":KINDS[kind],"price_xof":o.price_xof,"deposit_xof":o.deposit_xof,"advance_xof":o.advance_xof,"fees_xof":o.fees_xof,"bedrooms":o.bedrooms,"bathrooms":o.bathrooms,"features":o.features,"landmark":o.landmark,"region":loc.region,"city":loc.city,"district":loc.district,"area_m2":target.area_m2,"organization":o.organization.name,"organization_kind":o.organization.kind,"phone":o.phone,"whatsapp":o.whatsapp,"photos":[str(p.reference) for p in o.photos.all()],"published_at":o.published_at}
    if private:
        checks=publication_checks(o,bool(result["photos"]))
        result.update(id=o.pk,state=o.state,reason=o.reason,property_id=o.property_id,unit_id=o.unit_id,parcel_id=o.parcel_id,asset=target.name,branch=o.branch.name,eligible=all(c["ok"] for c in checks),publication_checks=checks)
    return result

def filters(request,qs,private=False):
    q=request.query_params.get("q","").strip()[:100]
    if q:
        matches=[k for k,label in KINDS.items() if q.casefold() in label.casefold()]
        qs=qs.filter(Q(title__icontains=q)|Q(property__city__icontains=q)|Q(property__district__icontains=q)|Q(parcel__city__icontains=q)|Q(parcel__district__icontains=q)|Q(organization__name__icontains=q)|Q(property__region__icontains=q)|Q(parcel__region__icontains=q)|Q(unit__kind__in=matches)|Q(unit__isnull=True,property__kind__in=matches)|(Q(parcel__isnull=False) if "parcel" in matches else Q(pk__in=[])))
    offer=request.query_params.get("offer","")
    if offer:
        if offer not in ("rent","sale"): raise ValidationError("Type d’offre invalide.")
        qs=qs.filter(offer=offer)
    kind=request.query_params.get("kind","")
    if kind:
        if kind not in KINDS: raise ValidationError("Catégorie invalide.")
        qs=qs.filter(parcel__isnull=False) if kind=="parcel" else qs.filter(parcel__isnull=True).filter(Q(unit__isnull=False,unit__kind=kind)|Q(unit__isnull=True,property__kind=kind))
    for param,op in (("min_price","gte"),("max_price","lte")):
        val=request.query_params.get(param,"")
        if val:
            try: n=int(val)
            except ValueError: raise ValidationError("Prix invalide.")
            if not 0<=n<=10**12: raise ValidationError("Prix invalide.")
            qs=qs.filter(**{"price_xof__"+op:n})
    if private:
        state=request.query_params.get("state","")
        if state:
            if state not in dict(Listing._meta.get_field("state").choices): raise ValidationError("Statut invalide.")
            qs=qs.filter(state=state)
    return qs

@never_cache
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def public_list(request):
    qs=filters(request,public_queryset())
    refs=request.query_params.get("references")
    if refs is not None:
        if len(refs)>3700: raise ValidationError("Trop de favoris.")
        try:
            values=[uuid.UUID(v) for v in refs.split(",") if v]
        except (ValueError,AttributeError): raise ValidationError("Favoris invalides.")
        if len(values)>100: raise ValidationError("Trop de favoris.")
        qs=qs.filter(reference__in=values)
    sort=request.query_params.get("sort","recent")
    order={"recent":["-published_at","-pk"],"price_asc":["price_xof","pk"],"price_desc":["-price_xof","pk"]}
    if sort not in order: raise ValidationError("Tri invalide.")
    return page(request,related(qs).order_by(*order[sort]),data)

@never_cache
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def public_detail(request,reference):
    return Response(data(find(related(public_queryset()),reference=reference)))

def image_response(p):
    r=HttpResponse(bytes(p.data),content_type="image/jpeg")
    r["X-Content-Type-Options"]="nosniff";r["Content-Security-Policy"]="sandbox; default-src 'none'"
    return r

@never_cache
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def public_photo(request,reference,photo):
    o=find(public_queryset(),reference=reference)
    return image_response(find(o.photos.all(),reference=photo))

def targets(org,m,kind,offer):
    codes=permission_codes(m)
    bs=branches(org,m,True)
    field="rent_xof" if offer=="rent" else "sale_xof"
    if kind=="parcel":
        if "land.view" not in codes or offer!="sale": raise PermissionDenied()
        return Parcel.objects.filter(organization=org,branch__in=bs,status="available")
    if "property.view" not in codes: raise PermissionDenied()
    ps=visible(org,m).filter(branch__in=bs)
    if kind=="property": return ps.filter(container=False,status="available",**{field+"__gt":0})
    if kind=="unit": return Unit.objects.filter(property__in=ps.filter(container=True,status__in=["available","occupied"]),status="available",**{field+"__gt":0})
    raise NotFound()

@never_cache
@api_view(["GET"])
def choices(request,org_id,kind):
    org,m=access(request,org_id,"listing.publish")
    offer=request.query_params.get("offer","rent")
    if offer not in ("rent","sale"): raise ValidationError("Type invalide.")
    qs=targets(org,m,kind,offer);q=request.query_params.get("q","").strip()[:100]
    if q: qs=qs.filter(Q(name__icontains=q)|Q(property__name__icontains=q)) if kind=="unit" else qs.filter(name__icontains=q)
    def row(o):
        p=o.property if kind=="unit" else o
        return {"id":o.pk,"label":(p.name+" · " if kind=="unit" else "")+o.name,"property_id":p.pk if kind!="parcel" else None,"price_xof":o.price_xof if kind=="parcel" else getattr(o,"rent_xof" if offer=="rent" else "sale_xof"),"city":p.city}
    return page(request,qs.order_by("name","pk"),row)

def assign_target(org,m,o,d):
    parcel_id=d["parcel_id"];prop_id=d["property_id"];unit_id=d["unit_id"];offer=d["offer"]
    if bool(parcel_id)==bool(prop_id) or unit_id and not prop_id: raise ValidationError("Sélectionnez un seul bien.")
    if parcel_id:
        target=find(targets(org,m,"parcel",offer),pk=parcel_id);o.parcel=target;o.property=None;o.unit=None;o.branch=target.branch;o.price_xof=target.price_xof
    else:
        if unit_id:
            target=find(targets(org,m,"unit",offer),pk=unit_id,property_id=prop_id);o.property=target.property;o.unit=target
        else:
            target=find(targets(org,m,"property",offer),pk=prop_id);o.property=target;o.unit=None
        o.parcel=None;o.branch=o.property.branch;o.price_xof=target.rent_xof if offer=="rent" else target.sale_xof
    o.offer=offer

def content(o,d):
    if not d["confirmed"]: raise ValidationError("Confirmez le droit de publication et le consentement au contact.")
    if d["offer"]=="sale" and (d["deposit_xof"] or d["advance_xof"]): raise ValidationError("Caution et avance réservées aux locations.")
    for k in ("title","description","deposit_xof","advance_xof","fees_xof","bedrooms","bathrooms","features","landmark","phone","whatsapp"): setattr(o,k,d[k])

@never_cache
@api_view(["GET","POST"])
def listings(request,org_id):
    if request.method=="GET":
        org,m=access(request,org_id)
        return page(request,related(filters(request,scope(org,m),True)).order_by("-updated_at","-pk"),lambda x:data(x,True))
    d=parse(ListingInput,request)
    with transaction.atomic():
        org,m=access(request,org_id,"listing.publish",True)
        if scope(org,m).filter(request_key=d["request_key"]).exists(): raise ValidationError("Création déjà enregistrée. Actualisez la liste.")
        ensure_capacity(org,"max_listings")
        o=Listing(organization=org,actor=request.user,request_key=d["request_key"]);assign_target(org,m,o,d);content(o,d)
        try:
            with transaction.atomic(): o.save()
        except IntegrityError: raise ValidationError("Une annonce existe déjà pour ce bien et ce type d’offre.")
        audit(org,request.user,"listing.created",o.pk)
    return Response(data(o,True),status=201)

@never_cache
@api_view(["GET","PATCH"])
def detail(request,org_id,pk):
    if request.method=="GET":
        org,m=access(request,org_id);return Response(data(find(related(scope(org,m)),pk=pk),True))
    d=parse(ListingInput,request)
    with transaction.atomic():
        org,m=access(request,org_id,"listing.publish",True);o=find(scope(org,m),pk=pk)
        if o.state not in EDITABLE: raise ValidationError("Retirez l’annonce avant modification.")
        if (o.parcel_id,o.property_id,o.unit_id,o.offer)!=(d["parcel_id"],d["property_id"],d["unit_id"],d["offer"]): raise ValidationError("Le bien et le type d’offre ne peuvent pas changer.")
        assign_target(org,m,o,d);content(o,d);o.state="draft";o.reason="";o.save()
        audit(org,request.user,"listing.updated",o.pk)
    return Response(data(o,True))

def transition(o,d):
    if not d["confirmed"]: raise ValidationError("Confirmation requise.")
    action=d["action"];state=o.state
    if action=="submit":
        if state not in EDITABLE: raise ValidationError("Cette annonce ne peut pas être soumise dans son état actuel.")
        missing=[c["help"] for c in publication_checks(o) if not c["ok"]]
        if missing: raise ValidationError(" ".join(missing))
        o.state="pending";o.reason=""
    elif action=="withdraw":
        if state not in ("draft","pending","published","rejected"): raise ValidationError("Retrait non autorisé.")
        if not d["reason"]: raise ValidationError("Motif obligatoire.")
        o.state="withdrawn";o.reason=d["reason"]
    elif action=="archive":
        if state not in EDITABLE or not d["reason"]: raise ValidationError("Retirez d’abord l’annonce et indiquez le motif.")
        o.state="archived";o.reason=d["reason"];o.photos.all().delete()
    elif action=="approve":
        if state!="pending": raise ValidationError("L’annonce doit être en attente de modération.")
        missing=[c["help"] for c in publication_checks(o) if not c["ok"]]
        if missing: raise ValidationError(" ".join(missing))
        o.state="published";o.reason="";o.published_at=timezone.now()
    elif action=="reject":
        if state not in ("pending","published") or not d["reason"]: raise ValidationError("Motif obligatoire et annonce à vérifier ou publiée.")
        o.state="rejected";o.reason=d["reason"]
    o.save()

@never_cache
@api_view(["POST"])
def decision(request,org_id,pk):
    d=parse(Decision,request)
    if d["action"] not in ("submit","withdraw","archive"): raise PermissionDenied()
    with transaction.atomic():
        org,m=access(request,org_id,"listing.publish" if d["action"]=="submit" else "listing.unpublish",True)
        o=find(scope(org,m),pk=pk);transition(o,d);audit(org,request.user,"listing."+d["action"],o.pk,{"reason":d["reason"]})
    return Response(data(o,True))

def sanitize(f):
    if not f or not 0<f.size<=MAX_IMAGE: raise ValidationError("Image de 8 Mio maximum.")
    try:
        with Image.open(f,formats=["JPEG","PNG","WEBP"]) as im:
            if im.width*im.height>20000000 or getattr(im,"is_animated",False): raise ValidationError("Image fixe de 20 mégapixels maximum.")
            im=ImageOps.exif_transpose(im);im.thumbnail((1600,1200))
            # New pixel buffer: discard EXIF, GPS, ICC, XMP and other original metadata.
            clean=Image.new("RGB",im.size,"white");rgba=im.convert("RGBA");clean.paste(rgba,mask=rgba.getchannel("A"))
            buf=BytesIO();clean.save(buf,format="JPEG",quality=85,optimize=True);raw=buf.getvalue()
    except (UnidentifiedImageError,OSError,ValueError,TypeError,SyntaxError,Image.DecompressionBombError,MemoryError): raise ValidationError("Image JPEG, PNG ou WebP invalide.")
    if len(raw)>2*1024*1024: raise ValidationError("Image compressée trop volumineuse.")
    return raw

@never_cache
@api_view(["POST"])
def upload(request,org_id,pk):
    org,m=access(request,org_id,"listing.publish");find(scope(org,m),pk=pk)
    if not rate_allowed(request,"listing-image",str(request.user.pk),limit=30,window=3600): return Response({"detail":"Trop de téléversements."},status=429)
    if request.data.get("confirmed")!="true": raise ValidationError("Confirmez que cette photo réelle peut être rendue publique.")
    raw=sanitize(request.FILES.get("file"));digest=hashlib.sha256(raw).hexdigest()
    with transaction.atomic():
        org,m=access(request,org_id,"listing.publish",True);o=find(scope(org,m),pk=pk)
        if o.state not in EDITABLE: raise ValidationError("Retirez l’annonce avant modification.")
        if o.photos.count()>=6 or o.photos.filter(sha256=digest).exists(): raise ValidationError("Photo déjà présente ou limite de six photos.")
        ListingPhoto.objects.create(listing=o,data=raw,size=len(raw),sha256=digest)
        o.state="draft";o.save(update_fields=["state","updated_at"])
        audit(org,request.user,"listing.photo_added",o.pk)
    return Response(data(o,True),status=201)

@never_cache
@api_view(["GET","DELETE"])
def private_photo(request,org_id,pk,photo):
    if request.method=="GET":
        org,m=access(request,org_id);o=find(scope(org,m),pk=pk)
        return image_response(find(o.photos.all(),reference=photo))
    with transaction.atomic():
        org,m=access(request,org_id,"listing.publish",True);o=find(scope(org,m),pk=pk)
        if o.state not in EDITABLE: raise ValidationError("Retirez l’annonce avant modification.")
        find(o.photos.all(),reference=photo).delete();o.state="draft";o.save(update_fields=["state","updated_at"])
        audit(org,request.user,"listing.photo_removed",o.pk)
    return Response(status=204)

@never_cache
@api_view(["GET"])
@permission_classes([PlatformAdmin])
def moderation(request):
    qs=filters(request,Listing.objects.all(),True)
    if not request.query_params.get("state"): qs=qs.filter(state="pending")
    return page(request,related(qs).order_by("-updated_at","-pk"),lambda x:data(x,True))

@never_cache
@api_view(["POST"])
@permission_classes([PlatformAdmin])
def moderate(request,pk):
    d=parse(Decision,request)
    if d["action"] not in ("approve","reject"): raise PermissionDenied()
    with transaction.atomic():
        first=find(Listing.objects.all(),pk=pk)
        org=Organization.objects.select_for_update().get(pk=first.organization_id)
        o=find(Listing.objects.filter(organization=org),pk=pk)
        transition(o,d);log(request.user,"listing."+d["action"],o.reference,{"reason":d["reason"]})
        audit(org,request.user,"listing."+d["action"],o.pk,{"reason":d["reason"]})
        from notifications.services import owner_notice
        owner_notice(org,f"listing:{o.pk}:{o.updated_at.isoformat()}","listing","Annonce approuvée" if d["action"]=="approve" else "Annonce à corriger","Consultez votre annonce dans Mes annonces pour connaître la décision.")
    return Response(data(o,True))

@never_cache
@api_view(["GET"])
@permission_classes([PlatformAdmin])
def moderation_photo(request,pk,photo):
    o=find(Listing.objects.all(),pk=pk);return image_response(find(o.photos.all(),reference=photo))

@never_cache
@api_view(["GET"])
@permission_classes([PlatformAdmin])
def moderation_detail(request,pk):
    return Response(data(find(related(Listing.objects.all()),pk=pk),True))
