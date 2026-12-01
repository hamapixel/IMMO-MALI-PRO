import hashlib
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from accounts.security import rate_allowed
from organizations.views import object_payload
from organizations.services import audit, permission_codes
from properties.views import checked, founder, page, parse
from properties.models import Property
from .models import Client, Ownership, Mandate, ClientDocument
from .services import ensure_capacity

ROLES={"landlord":("is_landlord","property.landlord.view","property.landlord.manage"),"tenant":("is_tenant","tenant.view","tenant.manage"),"buyer":("is_buyer","land.view","land.manage"),"seller":("is_seller","land.view","land.manage")}
MAX_FILE=2*1024*1024

class ClientInput(serializers.Serializer):
    kind=serializers.ChoiceField(choices=Client._meta.get_field("kind").choices)
    first_name=serializers.CharField(max_length=100,allow_blank=True,required=False)
    last_name=serializers.CharField(max_length=100,allow_blank=True,required=False)
    company_name=serializers.CharField(max_length=150,allow_blank=True,required=False)
    phone=serializers.RegexField(r"^\+?[0-9 ()-]{5,23}$",allow_blank=True,required=False)
    whatsapp=serializers.RegexField(r"^\+?[0-9 ()-]{5,23}$",allow_blank=True,required=False)
    email=serializers.EmailField(allow_blank=True,required=False)
    address=serializers.CharField(max_length=250,allow_blank=True,required=False)
    birth_date=serializers.DateField(allow_null=True,required=False)
    identity_kind=serializers.CharField(max_length=50,allow_blank=True,required=False)
    identity_number=serializers.CharField(max_length=100,allow_blank=True,required=False)
    notes=serializers.CharField(max_length=3000,allow_blank=True,required=False)
    active=serializers.BooleanField(required=False)
    def validate_birth_date(self,v):
        if v and v>timezone.localdate():
            raise serializers.ValidationError("Date de naissance future.")
        return v

class MandateInput(serializers.Serializer):
    ownership_id=serializers.IntegerField(min_value=1,max_value=2**63-1)
    starts_on=serializers.DateField()
    ends_on=serializers.DateField(allow_null=True,required=False)
    commission_kind=serializers.ChoiceField(choices=["percent","fixed"])
    commission_value=serializers.DecimalField(max_digits=14,decimal_places=2,min_value=0)
    terms=serializers.CharField(max_length=5000,allow_blank=True,required=False)

def client_access(request,org_id,role,write=False,lock=False):
    if role not in ROLES:
        raise NotFound()
    field,view,manage=ROLES[role]
    org,m=checked(request,org_id,manage if write else view,lock=lock)
    if role=="landlord" and org.kind!="agency":
        raise PermissionDenied("Réservé aux agences immobilières.")
    return org,m,field

def client_queryset(org,m,field):
    qs=Client.objects.filter(organization=org,**{field:True})
    return qs if founder(org,m) else qs.filter(members=m)

def get_client(org,m,field,pk):
    c=client_queryset(org,m,field).filter(pk=pk).first()
    if not c: raise NotFound()
    return c

def name(c):
    return c.company_name if c.kind=="company" else " ".join(filter(None,[c.first_name,c.last_name]))

def data(c,private=False):
    result={"id":c.pk,"reference":str(c.reference),"name":name(c),"kind":c.kind,"first_name":c.first_name,"last_name":c.last_name,"company_name":c.company_name,
        "phone":c.phone,"whatsapp":c.whatsapp,"email":c.email,"address":c.address,"is_landlord":c.is_landlord,"is_tenant":c.is_tenant,"is_buyer":c.is_buyer,"is_seller":c.is_seller,"active":c.active}
    if private:
        result.update(birth_date=c.birth_date,identity_kind=c.identity_kind,identity_number=c.identity_number,notes=c.notes)
    return result

def validate_client(c):
    if c.kind=="person":
        if not c.first_name.strip() or not c.last_name.strip(): raise ValidationError("Nom et prénom obligatoires.")
        c.company_name=""
    else:
        if not c.company_name.strip(): raise ValidationError("Raison sociale obligatoire.")
        c.first_name=c.last_name=""
        c.birth_date=None
    if c.pk and not c.active and c.leases.filter(status="active").exists():
        raise ValidationError("Terminez les baux actifs avant de désactiver le locataire.")
    if c.pk and not c.active and c.ownerships.filter(mandates__status="active").exists():
        raise ValidationError("Terminez les mandats actifs avant de désactiver le client.")

    if c.pk and not c.active and (c.purchases.filter(state="active").exists() or c.sales_as_seller.filter(state__in=["active","completed"]).exists()):
        raise ValidationError("Cette fiche est protégée par un dossier de vente.")
    if c.pk and not c.active and (c.land_reservations.filter(state="active").exists() or c.land_parcels.exclude(status="sold").exists()):
        raise ValidationError("Terminez les réservations et dossiers fonciers avant de désactiver ce client.")

def require_all_manage(org,m,c):
    codes=permission_codes(m)
    for field,_,manage in ROLES.values():
        if getattr(c,field) and manage not in codes: raise PermissionDenied()

@never_cache
@api_view(["GET","POST"])
def clients(request,org_id,role):
    if request.method=="GET":
        org,m,field=client_access(request,org_id,role)
        qs=client_queryset(org,m,field)
        q=request.query_params.get("q","").strip()[:100]
        if q:
            qs=qs.filter(Q(first_name__icontains=q)|Q(last_name__icontains=q)|Q(company_name__icontains=q)|Q(phone__icontains=q)|Q(reference__icontains=q))
        state=request.query_params.get("active")
        if state in ("true","false"): qs=qs.filter(active=state=="true")
        return page(request,qs.order_by("-created_at","id"),data)
    with transaction.atomic():
        org,m,field=client_access(request,org_id,role,True,True)
        d=parse(ClientInput,request)
        if not founder(org,m) and any(k in d for k in ("birth_date","identity_kind","identity_number","notes")):
            raise PermissionDenied("Les informations privées sont réservées au directeur.")
        ensure_capacity(org,"max_clients")
        c=Client(organization=org,**{field:True},**d)
        validate_client(c);c.save()
        if not founder(org,m): c.members.add(m)
        audit(org,request.user,"client.created",c.pk,{"role":role})
    return Response(data(c,founder(org,m)),status=201)

@never_cache
@api_view(["GET","PATCH"])
def detail(request,org_id,role,client_id):
    if request.method=="GET":
        org,m,field=client_access(request,org_id,role)
        return Response(data(get_client(org,m,field,client_id),founder(org,m)))
    with transaction.atomic():
        org,m,field=client_access(request,org_id,role,True,True)
        c=get_client(org,m,field,client_id)
        require_all_manage(org,m,c)
        d=parse(ClientInput,request,True)
        if not founder(org,m) and any(k in d for k in ("birth_date","identity_kind","identity_number","notes")):
            raise PermissionDenied()
        for k,v in d.items(): setattr(c,k,v)
        validate_client(c);c.save()
        if not c.active:
            c.portal_grants.filter(state__in=['issued','pending','active']).update(state='revoked',revoked_at=timezone.now())
        audit(org,request.user,"client.updated",c.pk)
    return Response(data(c,founder(org,m)))

@never_cache
@api_view(["POST"])
def add_role(request,org_id,role,client_id):
    with transaction.atomic():
        org,m,field=client_access(request,org_id,role,True,True)
        if not founder(org,m): raise PermissionDenied()
        c=get_client(org,m,field,client_id)
        payload=object_payload(request)
        target=payload.get("role")
        action=payload.get("action","add")
        if action not in ("add","remove"): raise ValidationError("Action invalide.")
        if not isinstance(target,str) or target not in ROLES: raise ValidationError("Relation invalide.")
        target_field,_,manage=ROLES[target]
        if manage not in permission_codes(m) or (target=="landlord" and org.kind!="agency"): raise PermissionDenied()
        if action=="remove":
            if not getattr(c,target_field): raise ValidationError("Cette relation n’existe pas.")
            if sum(bool(getattr(c,f)) for f,_,_ in ROLES.values())<=1: raise ValidationError("Conservez au moins une relation sur cette fiche.")
            if target=="landlord" and (c.ownerships.exists() or c.owner_shares.exists() or c.owner_payouts.exists() or c.owner_charges.exists()):
                raise ValidationError("Relation bailleur protégée : cette fiche possède un bien rattaché, un mandat ou un historique financier.")
            if target in ("tenant","buyer") and c.converted_prospects.filter(conversion_role=target).exists():
                raise ValidationError("Relation protégée par un historique de prospection.")
            if target=="tenant" and c.leases.exists():
                raise ValidationError("Relation locataire protégée : cette fiche possède un historique de baux.")
            if target=="buyer" and (c.land_reservations.exists() or c.purchases.exists()):
                raise ValidationError("Relation acheteur protégée par un historique de réservation.")
            if target=="seller" and (c.land_parcels.exists() or c.sales_as_seller.exists()):
                raise ValidationError("Relation vendeur protégée par un historique foncier.")
            reason=payload.get("reason")
            if not isinstance(reason,str) or not reason.strip() or len(reason)>500:
                raise ValidationError("Indiquez le motif du retrait (500 caractères maximum).")
            setattr(c,target_field,False);c.save(update_fields=[target_field])
            audit(org,request.user,"client.role_removed",c.pk,{"role":target,"reason":reason.strip()})
        elif not getattr(c,target_field):
            if payload.get("confirmed") is not True:
                raise ValidationError("Confirmez explicitement la seconde relation du client.")
            setattr(c,target_field,True);c.save(update_fields=[target_field])
            audit(org,request.user,"client.role_added",c.pk,{"role":target})
    return Response(data(c,True))

@never_cache
@api_view(["GET","PATCH"])
def assignments(request,org_id,role,client_id):
    with transaction.atomic():
        org,m,field=client_access(request,org_id,role,request.method=="PATCH",request.method=="PATCH")
        if not founder(org,m): raise PermissionDenied()
        c=get_client(org,m,field,client_id)
        if request.method=="GET":
            return Response({"member_ids":list(c.members.values_list("pk",flat=True)),"members":[{"id":x.pk,"name":x.user.display_name or x.user.username} for x in org.memberships.filter(active=True,user__is_active=True).exclude(user_id=org.founder_id).select_related("user")[:1000]]})
        ids=object_payload(request).get("member_ids")
        if not isinstance(ids,list) or len(ids)>1000 or any(type(i) is not int or not 0<i<2**63 for i in ids): raise ValidationError("Collaborateurs invalides.")
        members=list(org.memberships.filter(pk__in=set(ids),active=True,user__is_active=True).exclude(user_id=org.founder_id))
        if len(members)!=len(set(ids)): raise ValidationError("Collaborateurs invalides.")
        c.members.set(members);audit(org,request.user,"client.assignment",c.pk,{"member_ids":ids})
    return Response({"member_ids":ids})

def contract_access(request,org_id,lock=False):
    org,m=checked(request,org_id,"property.mandate.manage",lock=lock,owner=True)
    if org.kind!="agency": raise PermissionDenied("Réservé aux agences.")
    return org,m

def ownership_data(o):
    return {"id":o.pk,"client_id":o.client_id,"client_name":name(o.client),"property_id":o.property_id,"property_name":o.property.name,"property_reference":str(o.property.reference)}

@never_cache
@api_view(["GET","POST"])
def ownerships(request,org_id):
    if request.method=="GET":
        org,_=contract_access(request,org_id)
        qs=Ownership.objects.filter(client__organization=org,property__organization=org).select_related("client","property")
        q=request.query_params.get("q","").strip()[:100]
        if q: qs=qs.filter(Q(client__first_name__icontains=q)|Q(client__last_name__icontains=q)|Q(client__company_name__icontains=q)|Q(property__name__icontains=q))
        return page(request,qs.order_by("-id"),ownership_data)
    with transaction.atomic():
        org,_=contract_access(request,org_id,True)
        d=object_payload(request)
        if any(type(d.get(k)) is not int or not 0<d[k]<2**63 for k in ("client_id","property_id")): raise ValidationError("Sélection invalide.")
        c=Client.objects.filter(pk=d["client_id"],organization=org,is_landlord=True,active=True).first()
        p=Property.objects.filter(pk=d["property_id"],organization=org).first()
        if not c or not p: raise NotFound()
        if p.sales.filter(state__in=["active","completed"]).exists(): raise ValidationError("Bien protégé par une vente.")
        if Ownership.objects.filter(client=c,property=p).exists(): raise ValidationError("Ce rattachement existe déjà.")
        o=Ownership.objects.create(client=c,property=p)
        audit(org,request.user,"ownership.created",o.pk,{"client_id":c.pk,"property_id":p.pk})
    return Response(ownership_data(o),status=201)

def mandate_data(m):
    return {"id":m.pk,"reference":str(m.reference),"ownership":ownership_data(m.ownership),"starts_on":m.starts_on,"ends_on":m.ends_on,
        "commission_kind":m.commission_kind,"commission_value":str(m.commission_value),"terms":m.terms,"status":m.status,"closed_reason":m.closed_reason}

def validate_mandate(m):
    if m.ends_on and m.ends_on<m.starts_on: raise ValidationError("Dates invalides.")
    if m.commission_kind=="percent" and m.commission_value>100: raise ValidationError("Le pourcentage doit être compris entre 0 et 100.")
    if m.commission_kind=="fixed" and m.commission_value%1: raise ValidationError("Le montant FCFA doit être entier.")
    if not m.ownership.client.active: raise ValidationError("Bailleur inactif.")

def get_ownership(org,pk):
    o=Ownership.objects.filter(pk=pk,client__organization=org,property__organization=org).select_related("client","property").first()
    if not o: raise NotFound()
    return o

def get_mandate(org,pk):
    m=Mandate.objects.filter(pk=pk,organization=org,ownership__client__organization=org,ownership__property__organization=org).select_related("ownership__client","ownership__property").first()
    if not m: raise NotFound()
    return m

@never_cache
@api_view(["GET","POST"])
def mandates(request,org_id):
    if request.method=="GET":
        org,_=contract_access(request,org_id)
        qs=Mandate.objects.filter(organization=org,ownership__client__organization=org,ownership__property__organization=org).select_related("ownership__client","ownership__property")
        q=request.query_params.get("q","").strip()[:100]
        if q: qs=qs.filter(Q(ownership__client__first_name__icontains=q)|Q(ownership__client__last_name__icontains=q)|Q(ownership__client__company_name__icontains=q)|Q(ownership__property__name__icontains=q)|Q(reference__icontains=q))
        status=request.query_params.get("status")
        if status: qs=qs.filter(status=status)
        return page(request,qs.order_by("-created_at","id"),mandate_data)
    with transaction.atomic():
        org,_=contract_access(request,org_id,True)
        d=parse(MandateInput,request)
        o=get_ownership(org,d.pop("ownership_id"))
        ensure_capacity(org,"max_contracts")
        m=Mandate(organization=org,ownership=o,**d);validate_mandate(m);m.save()
        audit(org,request.user,"mandate.created",m.pk)
    return Response(mandate_data(m),status=201)

@never_cache
@api_view(["GET","PATCH"])
def mandate_detail(request,org_id,mandate_id):
    if request.method=="GET":
        org,_=contract_access(request,org_id)
        return Response(mandate_data(get_mandate(org,mandate_id)))
    with transaction.atomic():
        org,_=contract_access(request,org_id,True)
        m=get_mandate(org,mandate_id)
        if m.status!="draft": raise ValidationError("Seul un brouillon peut être modifié.")
        d=parse(MandateInput,request,True)
        if "ownership_id" in d: m.ownership=get_ownership(org,d.pop("ownership_id"))
        for k,v in d.items(): setattr(m,k,v)
        validate_mandate(m);m.save()
        audit(org,request.user,"mandate.updated",m.pk)
    return Response(mandate_data(m))

@never_cache
@api_view(["POST"])
def transition(request,org_id,mandate_id):
    with transaction.atomic():
        org,_=contract_access(request,org_id,True)
        m=get_mandate(org,mandate_id);d=object_payload(request);action=d.get("action")
        if action=="activate" and m.status=="draft":
            validate_mandate(m)
            if m.ownership.property.status in ("sale_locked","sold"): raise ValidationError("Bien protégé par une vente.")
            if m.ends_on and m.ends_on<timezone.localdate(): raise ValidationError("Mandat déjà expiré.")
            if m.starts_on>timezone.localdate(): raise ValidationError("La date de début n’est pas encore atteinte.")
            if Mandate.objects.filter(organization=org,ownership__property=m.ownership.property,status="active").exclude(pk=m.pk).exists():
                raise ValidationError("Un mandat actif existe déjà pour ce bien. Terminez-le avant activation.")
            m.status="active"
        elif action=="end" and m.status=="active":
            reason=d.get("reason")
            if not isinstance(reason,str) or not 1<=len(reason.strip())<=500: raise ValidationError("Motif obligatoire.")
            m.status="ended";m.closed_reason=reason.strip()
        else: raise ValidationError("Transition interdite.")
        m.save();audit(org,request.user,"mandate."+m.status,m.pk)
    return Response(mandate_data(m))

def doc_access(request,org_id,role,client_id,write=False,lock=False):
    org,m,field=client_access(request,org_id,role,write,lock)
    if not founder(org,m): raise PermissionDenied()
    return org,get_client(org,m,field,client_id)

def document_data(d):
    return {"id":d.pk,"label":d.label,"size":d.size,"created_at":d.created_at}

@never_cache
@api_view(["GET","POST"])
def documents(request,org_id,role,client_id):
    if request.method=="GET":
        _,c=doc_access(request,org_id,role,client_id)
        return Response([document_data(d) for d in c.documents.defer("data").order_by("id")])
    doc_access(request,org_id,role,client_id,True)
    if not rate_allowed(request,"client-document",str(request.user.pk),limit=40,window=3600): return Response({"detail":"Trop de tentatives."},status=429)
    f=request.FILES.get("file");label=request.data.get("label")
    if not f or not 5<=f.size<=MAX_FILE or not isinstance(label,str) or not 1<=len(label.strip())<=100: raise ValidationError("PDF de 2 Mio maximum et libellé obligatoire.")
    raw=f.read(MAX_FILE+1)
    if len(raw)>MAX_FILE or not raw.startswith(b"%PDF-"): raise ValidationError("Format PDF obligatoire.")
    digest=hashlib.sha256(raw).hexdigest()
    with transaction.atomic():
        org,c=doc_access(request,org_id,role,client_id,True,True)
        ensure_capacity(org,"max_documents")
        if c.documents.count()>=6: raise ValidationError("Six documents maximum par fiche.")
        if c.documents.filter(sha256=digest).exists(): raise ValidationError("Document déjà présent.")
        d=ClientDocument.objects.create(client=c,label=label.strip(),data=raw,size=len(raw),sha256=digest)
        audit(org,request.user,"client.document_added",d.pk,{"client_id":c.pk})
    return Response(document_data(d),status=201)

@never_cache
@api_view(["GET","DELETE"])
def document(request,org_id,role,client_id,document_id):
    with transaction.atomic():
        org,c=doc_access(request,org_id,role,client_id,request.method=="DELETE",request.method=="DELETE")
        d=c.documents.filter(pk=document_id).first()
        if not d: raise NotFound()
        if request.method=="DELETE":
            d.delete();audit(org,request.user,"client.document_removed",document_id,{"client_id":c.pk})
            return Response(status=204)
        audit(org,request.user,"client.document_downloaded",d.pk,{"client_id":c.pk})
        r=HttpResponse(bytes(d.data),content_type="application/pdf")
        r["Content-Disposition"]=f'attachment; filename="client-document-{d.pk}.pdf"'
        r["X-Content-Type-Options"]="nosniff";r["Content-Security-Policy"]="sandbox; default-src 'none'"
        return r
