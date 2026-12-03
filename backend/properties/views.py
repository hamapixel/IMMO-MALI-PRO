from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from accounts.security import rate_allowed
from organizations.views import require_member, object_payload
from organizations.services import audit, permission_codes
from .models import Branch, Property, Unit, Photo
from .services import ensure_capacity, usage

MAX_IMAGE=2*1024*1024
MAX_PHOTOS=6

class BranchInput(serializers.Serializer):
    name=serializers.CharField(max_length=150)
    city=serializers.CharField(max_length=100,allow_blank=True,required=False)
    address=serializers.CharField(max_length=250,allow_blank=True,required=False)

class UnitInput(serializers.Serializer):
    name=serializers.CharField(max_length=150)
    kind=serializers.ChoiceField(choices=Unit._meta.get_field("kind").choices)
    status=serializers.ChoiceField(choices=[(k,v) for k,v in Unit._meta.get_field("status").choices if k not in ("sale_locked","sold")],required=False)
    rent_xof=serializers.IntegerField(min_value=0,max_value=10**12,required=False)
    sale_xof=serializers.IntegerField(min_value=0,max_value=10**12,required=False)
    area_m2=serializers.IntegerField(min_value=1,max_value=100000000,allow_null=True,required=False)
    description=serializers.CharField(max_length=3000,allow_blank=True,required=False)
    bedrooms=serializers.IntegerField(min_value=0,max_value=100,allow_null=True,required=False)
    living_rooms=serializers.IntegerField(min_value=0,max_value=100,allow_null=True,required=False)
    bathroom_location=serializers.ChoiceField(choices=Unit._meta.get_field('bathroom_location').choices,allow_blank=True,required=False)
    bathroom_access=serializers.ChoiceField(choices=Unit._meta.get_field('bathroom_access').choices,allow_blank=True,required=False)

class PropertyInput(UnitInput):
    branch_id=serializers.IntegerField(min_value=1)
    region=serializers.CharField(max_length=100)
    city=serializers.CharField(max_length=100)
    commune=serializers.CharField(max_length=100,allow_blank=True,required=False)
    district=serializers.CharField(max_length=100,allow_blank=True,required=False)
    landmark=serializers.CharField(max_length=200,allow_blank=True,required=False)
    latitude=serializers.DecimalField(max_digits=9,decimal_places=6,min_value=-90,max_value=90,allow_null=True,required=False)
    longitude=serializers.DecimalField(max_digits=9,decimal_places=6,min_value=-180,max_value=180,allow_null=True,required=False)
    container=serializers.BooleanField(required=False)

def checked(request,org_id,code=None,lock=False,owner=False):
    org,member=require_member(request,org_id,owner=owner,lock=lock)
    if code and code not in permission_codes(member):
        raise PermissionDenied("Cette fonctionnalité n’est pas autorisée.")
    return org,member

def founder(org,member):
    return org.founder_id==member.user_id

def visible(org,member):
    qs=Property.objects.filter(organization=org)
    return qs if founder(org,member) else qs.filter(members=member)

def prop(org,member,pk):
    p=visible(org,member).filter(pk=pk).first()
    if not p:
        raise NotFound()
    return p

def branch_for(org,member,pk):
    qs=Branch.objects.filter(organization=org,active=True)
    if not founder(org,member):
        qs=qs.filter(members=member)
    b=qs.filter(pk=pk).first()
    if not b:
        raise NotFound()
    return b

def parse(cls,request,partial=False):
    s=cls(data=object_payload(request),partial=partial)
    s.is_valid(raise_exception=True)
    return s.validated_data

def page(request,qs,serialize):
    try:
        number=max(1,min(100000,int(request.query_params.get("page",1))))
    except (TypeError,ValueError):
        raise ValidationError("Page invalide.")
    count=qs.count()
    pages=max(1,(count+11)//12)
    number=min(number,pages)
    return Response({"items":[serialize(x) for x in qs[(number-1)*12:number*12]],"count":count,"page":number,"pages":pages})

def branch_data(b):
    return {"id":b.pk,"name":b.name,"city":b.city,"address":b.address,"is_main":b.is_main,"active":b.active}

def unit_data(u):
    return {"id":u.pk,"reference":str(u.reference),"name":u.name,"kind":u.kind,"status":u.status,"rent_xof":u.rent_xof,"sale_xof":u.sale_xof,"area_m2":u.area_m2,"description":u.description,"bedrooms":u.bedrooms,"living_rooms":u.living_rooms,"bathroom_location":u.bathroom_location,"bathroom_access":u.bathroom_access}

def property_data(p,detail=False):
    data={**unit_data(p),"branch":branch_data(p.branch),"region":p.region,"city":p.city,"commune":p.commune,"district":p.district,"landmark":p.landmark,"latitude":str(p.latitude) if p.latitude is not None else None,"longitude":str(p.longitude) if p.longitude is not None else None,"container":p.container,"unit_count":p.units.count(),"photos":list(p.photos.order_by("id").values_list("id",flat=True))}
    return data

def assign_members(request,org,obj):
    ids=object_payload(request).get("member_ids")
    if not isinstance(ids,list) or len(ids)>1000 or any(type(x) is not int or not 0<x<2**63 for x in ids):
        raise ValidationError("Collaborateurs invalides.")
    members=list(org.memberships.filter(pk__in=set(ids),active=True,user__is_active=True).exclude(user_id=org.founder_id))
    if len(members)!=len(set(ids)):
        raise ValidationError("Collaborateurs invalides.")
    obj.members.set(members)
    audit(org,request.user,"property.assignment",obj.pk,{"object":obj._meta.model_name,"member_ids":ids})
    return Response({"member_ids":ids})

@never_cache
@api_view(["GET","POST"])
def branches(request,org_id):
    if request.method=="GET":
        org,m=checked(request,org_id)
        qs=Branch.objects.filter(organization=org)
        if not founder(org,m):
            if not permission_codes(m).intersection({"property.view","property.create","property.update"}):
                raise PermissionDenied()
            qs=qs.filter(Q(members=m)|Q(properties__members=m)).distinct()
        q=request.query_params.get("q","").strip()[:100]
        if q:
            qs=qs.filter(Q(name__icontains=q)|Q(city__icontains=q))
        return page(request,qs.order_by("-is_main","name","id"),branch_data)
    with transaction.atomic():
        org,_=checked(request,org_id,owner=True,lock=True)
        ensure_capacity(org,"max_agencies")
        d=parse(BranchInput,request)
        if org.branches.filter(name__iexact=d["name"]).exists():
            raise ValidationError("Ce nom de succursale existe déjà.")
        b=Branch.objects.create(organization=org,**d)
        audit(org,request.user,"branch.created",b.pk)
    return Response(branch_data(b),status=201)

@never_cache
@api_view(["PATCH"])
def branch_update(request,org_id,branch_id):
    with transaction.atomic():
        org,_=checked(request,org_id,owner=True,lock=True)
        b=org.branches.filter(pk=branch_id).first()
        if not b:
            raise NotFound()
        d=parse(BranchInput,request,True)
        if "name" in d and org.branches.exclude(pk=b.pk).filter(name__iexact=d["name"]).exists():
            raise ValidationError("Ce nom existe déjà.")
        for k,v in d.items():
            setattr(b,k,v)
        b.save()
        audit(org,request.user,"branch.updated",b.pk)
    return Response(branch_data(b))

@never_cache
@api_view(["GET","PATCH"])
def branch_assign(request,org_id,branch_id):
    with transaction.atomic():
        org,_=checked(request,org_id,owner=True,lock=request.method=="PATCH")
        b=org.branches.filter(pk=branch_id).first()
        if not b:
            raise NotFound()
        if request.method=="GET":
            return Response({"member_ids":list(b.members.values_list("pk",flat=True))})
        return assign_members(request,org,b)

@never_cache
@api_view(["GET"])
def context(request,org_id):
    org,m=checked(request,org_id)
    codes=permission_codes(m)
    if not founder(org,m) and not codes.intersection({"property.view","property.create","property.update"}):
        raise PermissionDenied()
    qs=Branch.objects.filter(organization=org,active=True)
    if not founder(org,m):
        qs=qs.filter(members=m)
    result={"branches":[branch_data(b) for b in qs.order_by("-is_main","name")[:1000]],"owner":founder(org,m)}
    if founder(org,m):
        result["members"]=[{"id":x.pk,"name":x.user.display_name or x.user.username} for x in org.memberships.filter(active=True,user__is_active=True).exclude(user_id=org.founder_id).select_related("user")[:1000]]
        result["usage"]=usage(org)
    return Response(result)

@never_cache
@api_view(["GET","POST"])
def properties(request,org_id):
    if request.method=="GET":
        org,m=checked(request,org_id,"property.view")
        qs=visible(org,m).select_related("branch")
        q=request.query_params.get("q","").strip()[:100]
        if q:
            qs=qs.filter(Q(name__icontains=q)|Q(city__icontains=q)|Q(district__icontains=q)|Q(reference__icontains=q))
        state=request.query_params.get("status")
        if state:
            qs=qs.filter(status=state)
        return page(request,qs.order_by("-created_at","id"),property_data)
    with transaction.atomic():
        org,m=checked(request,org_id,"property.create",lock=True)
        ensure_capacity(org,"max_properties")
        d=parse(PropertyInput,request)
        branch=branch_for(org,m,d.pop("branch_id"))
        if (d.get("latitude") is None)!=(d.get("longitude") is None):
            raise ValidationError("Renseignez les deux coordonnées GPS.")
        p=Property.objects.create(organization=org,branch=branch,**d)
        if not founder(org,m):
            p.members.add(m)
        audit(org,request.user,"property.created",p.pk)
    return Response(property_data(p,True),status=201)

@never_cache
@api_view(["GET","PATCH"])
def detail(request,org_id,property_id):
    if request.method=="GET":
        org,m=checked(request,org_id,"property.view")
        return Response(property_data(prop(org,m,property_id),True))
    with transaction.atomic():
        org,m=checked(request,org_id,"property.update",lock=True)
        p=prop(org,m,property_id)
        d=parse(PropertyInput,request,True)
        if p.status in ("sale_locked","sold"): raise ValidationError("Bien protégé par une vente.")
        if p.sales.filter(state__in=["active","completed"]).exists() and (d.get("branch_id",p.branch_id)!=p.branch_id or d.get("container",p.container)!=p.container):
            raise ValidationError("Structure et agence protégées par une vente de logement.")
        if "branch_id" in d:
            branch_id=d.pop("branch_id")
            if branch_id!=p.branch_id:
                if p.work_items.exclude(state__in=["done","cancelled","converted","lost"]).exists(): raise ValidationError("Terminez les activités ouvertes avant le transfert du bien.")
                if not founder(org,m):
                    raise PermissionDenied("Seul le directeur peut transférer un bien.")
                p.branch=branch_for(org,m,branch_id)
        from leases.models import Lease
        active = Lease.objects.filter(organization=org,property=p,status="active")
        if active.filter(unit__isnull=True).exists() and (d.get("status",p.status)!="occupied" or d.get("container",p.container)):
            raise ValidationError("Le statut du bien est lié à un bail actif.")
        if active.filter(unit__isnull=False).exists() and (d.get("status",p.status) in ("maintenance","inactive") or d.get("container",p.container) is False):
            raise ValidationError("Des logements de ce bien sont loués.")
        if d.get("container") is False and p.units.exists():
            raise ValidationError("Un bien contenant des unités ne peut pas devenir individuel.")
        for k,v in d.items():
            setattr(p,k,v)
        if (p.latitude is None)!=(p.longitude is None):
            raise ValidationError("Renseignez les deux coordonnées GPS.")
        p.save()
        audit(org,request.user,"property.updated",p.pk)
    return Response(property_data(p,True))

@never_cache
@api_view(["GET","PATCH"])
def property_assign(request,org_id,property_id):
    with transaction.atomic():
        org,m=checked(request,org_id,"property.view",lock=request.method=="PATCH",owner=True)
        p=prop(org,m,property_id)
        if request.method=="GET":
            return Response({"member_ids":list(p.members.values_list("pk",flat=True))})
        return assign_members(request,org,p)

@never_cache
@api_view(["GET","POST"])
def units(request,org_id,property_id):
    if request.method=="GET":
        org,m=checked(request,org_id,"property.view")
        p=prop(org,m,property_id)
        return page(request,p.units.order_by("name","id"),unit_data)
    with transaction.atomic():
        org,m=checked(request,org_id,"property.create",lock=True)
        p=prop(org,m,property_id)
        if not p.container:
            raise ValidationError("Ce bien ne contient pas de logements indépendants.")
        ensure_capacity(org,"max_properties")
        u=Unit.objects.create(property=p,**parse(UnitInput,request))
        audit(org,request.user,"unit.created",u.pk,{"property_id":p.pk})
    return Response(unit_data(u),status=201)

@never_cache
@api_view(["PATCH"])
def unit_update(request,org_id,property_id,unit_id):
    with transaction.atomic():
        org,m=checked(request,org_id,"property.update",lock=True)
        p=prop(org,m,property_id)
        u=p.units.filter(pk=unit_id).first()
        if not u:
            raise NotFound()
        d=parse(UnitInput,request,True)
        if p.status in ("sale_locked","sold") or u.status in ("sale_locked","sold"): raise ValidationError("Logement protégé par une vente.")
        from leases.models import Lease
        if Lease.objects.filter(organization=org,unit=u,status="active").exists() and d.get("status",u.status)!="occupied":
            raise ValidationError("Le statut du logement est lié à un bail actif.")
        for k,v in d.items():
            setattr(u,k,v)
        u.save()
        audit(org,request.user,"unit.updated",u.pk,{"property_id":p.pk})
    return Response(unit_data(u))

@never_cache
@api_view(["POST"])
def photo_upload(request,org_id,property_id):
    org,m=checked(request,org_id,"property.update")
    prop(org,m,property_id)
    if not rate_allowed(request,"property-photo",str(request.user.pk),limit=40,window=3600):
        return Response({"detail":"Trop de tentatives."},status=429)
    file=request.FILES.get("file")
    if not file or not 12<=file.size<=MAX_IMAGE:
        raise ValidationError("Image de 2 Mio maximum.")
    raw=file.read(MAX_IMAGE+1)
    mime="image/png" if raw.startswith(b"\x89PNG\r\n\x1a\n") and raw.endswith(b"IEND\xaeB`\x82") else "image/jpeg" if raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9") else None
    if not mime or len(raw)>MAX_IMAGE:
        raise ValidationError("Format JPEG ou PNG requis.")
    with transaction.atomic():
        org,m=checked(request,org_id,"property.update",lock=True)
        p=prop(org,m,property_id)
        if p.photos.count()>=MAX_PHOTOS:
            raise ValidationError("Six photos maximum par bien.")
        photo=Photo.objects.create(property=p,data=raw,mime=mime,size=len(raw))
        audit(org,request.user,"property.photo_added",photo.pk,{"property_id":p.pk})
    return Response({"id":photo.pk},status=201)

@never_cache
@api_view(["GET","DELETE"])
def photo(request,org_id,property_id,photo_id):
    with transaction.atomic():
        org,m=checked(request,org_id,"property.view" if request.method=="GET" else "property.update",lock=request.method=="DELETE")
        p=prop(org,m,property_id)
        image=p.photos.filter(pk=photo_id).first()
        if not image:
            raise NotFound()
        if request.method=="DELETE":
            image.delete()
            audit(org,request.user,"property.photo_removed",photo_id,{"property_id":p.pk})
            return Response(status=204)
        response=HttpResponse(bytes(image.data),content_type=image.mime)
        response["X-Content-Type-Options"]="nosniff"
        response["Content-Security-Policy"]="sandbox; default-src 'none'"
        return response
