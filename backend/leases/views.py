import base64
import json
from .clause_format import render_clauses
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.html import format_html
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from accounts.security import rate_allowed
from organizations.services import audit, permission_codes
from organizations.views import object_payload
from properties.views import checked, founder, page, parse, visible
from properties.models import Property, Unit
from clients.models import Client, Mandate
from clients.views import name as client_name
from clients.services import ensure_capacity
from .models import Lease, ContractTemplate

class LeaseInput(serializers.Serializer):
    tenant_id=serializers.IntegerField(min_value=1,max_value=2**63-1)
    property_id=serializers.IntegerField(min_value=1,max_value=2**63-1)
    unit_id=serializers.IntegerField(min_value=1,max_value=2**63-1,allow_null=True,required=False)
    template_id=serializers.IntegerField(min_value=1,max_value=2**63-1,allow_null=True,required=False)
    starts_on=serializers.DateField()
    ends_on=serializers.DateField(allow_null=True,required=False)
    rent_xof=serializers.IntegerField(min_value=1,max_value=10**12)
    deposit_xof=serializers.IntegerField(min_value=0,max_value=10**12,required=False)
    advance_xof=serializers.IntegerField(min_value=0,max_value=10**12,required=False)
    due_day=serializers.IntegerField(min_value=1,max_value=31)
    terms=serializers.CharField(max_length=5000,allow_blank=True,required=False)

class TemplateInput(serializers.Serializer):
    name=serializers.CharField(max_length=100)
    header=serializers.CharField(max_length=250,allow_blank=True,required=False)
    clauses=serializers.CharField(max_length=10000,allow_blank=True,required=False)
    active=serializers.BooleanField(required=False)
    copy_logo_from=serializers.IntegerField(min_value=1,max_value=2**63-1,required=False)
    remove_logo=serializers.BooleanField(required=False)

def access(request,org_id,write=False,validate=False,lock=False):
    org,m=checked(request,org_id,lock=lock)
    codes=permission_codes(m)
    if not ({"lease.create","lease.validate"} & codes): raise PermissionDenied()
    if write and "lease.create" not in codes: raise PermissionDenied()
    if validate and "lease.validate" not in codes: raise PermissionDenied()
    if not founder(org,m) and not {"property.view","tenant.view"}.issubset(codes): raise PermissionDenied()
    return org,m

def scoped(org,m):
    qs=Lease.objects.filter(organization=org,property__organization=org,tenant__organization=org).select_related("tenant","property","unit","template","mandate__ownership__client")
    return qs if founder(org,m) else qs.filter(property__members=m,tenant__members=m).distinct()

def find_lease(org,m,pk):
    obj=scoped(org,m).filter(pk=pk).first()
    if not obj: raise NotFound()
    return obj

def tenant_for(org,m,pk):
    qs=Client.objects.filter(organization=org,is_tenant=True,active=True)
    if not founder(org,m): qs=qs.filter(members=m)
    obj=qs.filter(pk=pk).first()
    if not obj: raise NotFound()
    return obj

def template_for(org,pk,active=True):
    qs=ContractTemplate.objects.filter(organization=org)
    if active: qs=qs.filter(active=True)
    obj=qs.filter(pk=pk).first()
    if not obj: raise NotFound()
    return obj

def template_data(t):
    return {"id":t.pk,"name":t.name,"header":t.header,"clauses":t.clauses,"active":t.active,"has_logo":bool(t.logo)}

def lease_data(l):
    snap=l.snapshot or {}
    return {"id":l.pk,"reference":str(l.reference),"tenant_id":l.tenant_id,"tenant_name":snap.get("tenant",client_name(l.tenant)),
        "property_id":l.property_id,"property_name":snap.get("property",l.property.name),"unit_id":l.unit_id,"unit_name":snap.get("unit",l.unit.name if l.unit else None),
        "template_id":l.template_id,"previous_id":l.previous_id,"mandate_id":l.mandate_id,"starts_on":l.starts_on,"ends_on":l.ends_on,"rent_xof":l.rent_xof,
        "deposit_xof":l.deposit_xof,"advance_xof":l.advance_xof,"due_day":l.due_day,"terms":l.terms,"status":l.status,"closed_reason":l.closed_reason,"closed_on":l.closed_on}

def apply_input(l,org,m,d):
    if "tenant_id" in d: l.tenant=tenant_for(org,m,d.pop("tenant_id"))
    if "property_id" in d:
        p=visible(org,m).filter(pk=d.pop("property_id")).first()
        if not p: raise NotFound()
        if l.property_id!=p.pk: l.unit=None
        l.property=p
    if "unit_id" in d:
        uid=d.pop("unit_id")
        l.unit=l.property.units.filter(pk=uid).first() if uid is not None else None
        if uid is not None and l.unit is None: raise NotFound()
    if "template_id" in d:
        tid=d.pop("template_id");l.template=template_for(org,tid) if tid is not None else None
    for k,v in d.items(): setattr(l,k,v)
    if l.property.container!=(l.unit_id is not None): raise ValidationError("Choisissez un logement individuel dans un ensemble, ou un bien autonome.")
    if l.unit_id and l.unit.property_id!=l.property_id: raise ValidationError("Logement invalide.")
    if l.ends_on and l.ends_on<l.starts_on: raise ValidationError("La fin doit être postérieure au début.")
    if l.previous_id:
        old=l.previous
        if (l.tenant_id,l.property_id,l.unit_id)!=(old.tenant_id,old.property_id,old.unit_id):
            raise ValidationError("Le renouvellement conserve le locataire et le bien.")
        if old.ends_on is None and old.closed_on is None: raise ValidationError("Terminez le bail sans durée avant renouvellement.")
        if l.starts_on<=(old.closed_on or old.ends_on): raise ValidationError("Le renouvellement doit commencer après le bail précédent.")

def snapshot(l,org):
    t=l.template
    return {"organization":org.name,"header":t.header if t else "","logo":t.logo if t else "","clauses":t.clauses if t else "",
            "tenant":client_name(l.tenant),"tenant_address":l.tenant.address,"property":l.property.name,"unit":l.unit.name if l.unit else None,
            "address":" · ".join(filter(None,[l.property.region,l.property.city,l.property.commune,l.property.district,l.property.landmark])),
            "landlord":client_name(l.mandate.ownership.client) if l.mandate_id else ("À confirmer lors de la validation du mandat" if org.kind=="agency" else org.name)}

@never_cache
@api_view(["GET","POST"])
def leases(request,org_id):
    if request.method=="GET":
        org,m=access(request,org_id);qs=scoped(org,m)
        q=request.query_params.get("q","").strip()[:100]
        if q: qs=qs.filter(Q(tenant__first_name__icontains=q)|Q(tenant__last_name__icontains=q)|Q(tenant__company_name__icontains=q)|Q(property__name__icontains=q)|Q(unit__name__icontains=q)|Q(reference__icontains=q))
        state=request.query_params.get("status")
        if state: qs=qs.filter(status=state)
        return page(request,qs.order_by("-created_at","id"),lease_data)
    with transaction.atomic():
        org,m=access(request,org_id,write=True,lock=True)
        ensure_capacity(org,"max_contracts");ensure_capacity(org,"max_leases")
        l=Lease(organization=org);apply_input(l,org,m,parse(LeaseInput,request));l.save()
        audit(org,request.user,"lease.created",l.pk)
    return Response(lease_data(l),status=201)

@never_cache
@api_view(["GET","PATCH"])
def detail(request,org_id,lease_id):
    if request.method=="GET":
        org,m=access(request,org_id);return Response(lease_data(find_lease(org,m,lease_id)))
    with transaction.atomic():
        org,m=access(request,org_id,write=True,lock=True);l=find_lease(org,m,lease_id)
        if l.status!="draft": raise ValidationError("Seul un brouillon est modifiable.")
        apply_input(l,org,m,parse(LeaseInput,request,True));l.save()
        audit(org,request.user,"lease.updated",l.pk)
    return Response(lease_data(l))

@never_cache
@api_view(["POST"])
def transition(request,org_id,lease_id):
    with transaction.atomic():
        org,m=access(request,org_id,validate=True,lock=True);l=find_lease(org,m,lease_id)
        d=object_payload(request);action=d.get("action");today=timezone.localdate()
        if action=="activate" and l.status=="draft":
            if not l.tenant.active or not l.tenant.is_tenant: raise ValidationError("Locataire inactif.")
            if l.starts_on>today or (l.ends_on and l.ends_on<today): raise ValidationError("Le bail doit couvrir la date du jour.")
            if l.property.container!=(l.unit_id is not None) or (l.unit_id and l.unit.property_id!=l.property_id): raise ValidationError("Structure du bien modifiée.")
            if l.template_id and not l.template.active: raise ValidationError("Modèle archivé.")
            if l.unit_id and l.property.status in ("maintenance","inactive","sale_locked","sold"): raise ValidationError("Ensemble indisponible.")
            target=l.unit or l.property
            if target.status!="available": raise ValidationError("Le bien ou logement doit être disponible.")
            active=Lease.objects.filter(organization=org,property=l.property,status="active")
            if (active.filter(Q(unit__isnull=True)|Q(unit_id=l.unit_id)).exists() if l.unit_id else active.exists()):
                raise ValidationError("Un bail actif existe déjà.")
            if l.previous_id and l.previous.status!="ended": raise ValidationError("Terminez le bail précédent.")
            if l.previous_id and l.previous.closed_on and l.starts_on<=l.previous.closed_on: raise ValidationError("Le renouvellement doit débuter après la clôture du bail précédent.")
            history=Lease.objects.filter(organization=org,property=l.property,status="ended",closed_on__gte=l.starts_on)
            if l.unit_id: history=history.filter(Q(unit__isnull=True)|Q(unit_id=l.unit_id))
            if l.ends_on: history=history.filter(starts_on__lte=l.ends_on)
            if history.exists():
                raise ValidationError("La période chevauche un bail déjà terminé.")
            if org.kind=="agency":
                l.mandate=Mandate.objects.filter(organization=org,ownership__property=l.property,ownership__client__organization=org,ownership__client__active=True,status="active",starts_on__lte=today).filter(Q(ends_on__isnull=True)|Q(ends_on__gte=today)).first()
                if not l.mandate: raise ValidationError("Un mandat actif et non expiré est requis pour ce bien.")
            l.snapshot=snapshot(l,org);l.status="active"
            target.status="occupied";target.save(update_fields=["status"])
        elif (action=="end" and l.status=="active") or (action=="cancel" and l.status=="draft"):
            reason=d.get("reason")
            if not isinstance(reason,str) or not 1<=len(reason.strip())<=500: raise ValidationError("Motif obligatoire.")
            if action=="end":
                target=l.unit or l.property;target.status="available";target.save(update_fields=["status"])
            l.status="ended" if action=="end" else "cancelled";l.closed_reason=reason.strip();l.closed_on=today
        else: raise ValidationError("Transition interdite.")
        l.save()
        if l.status in ("active","ended"):
            from rentals.services import generate
            generate(l)
        audit(org,request.user,"lease."+l.status,l.pk)
    return Response(lease_data(l))

@never_cache
@api_view(["POST"])
def renew(request,org_id,lease_id):
    with transaction.atomic():
        org,m=access(request,org_id,write=True,lock=True);old=find_lease(org,m,lease_id)
        if old.status not in ("active","ended"): raise ValidationError("Bail non renouvelable.")
        if old.renewals.exclude(status="cancelled").exists(): raise ValidationError("Un renouvellement existe déjà.")
        ensure_capacity(org,"max_contracts");ensure_capacity(org,"max_leases")
        d=parse(LeaseInput,request)
        l=Lease(organization=org,previous=old);apply_input(l,org,m,d);l.save()
        audit(org,request.user,"lease.renewed",l.pk,{"previous_id":old.pk})
    return Response(lease_data(l),status=201)

@never_cache
@api_view(["GET"])
def units(request,org_id,property_id):
    org,m=access(request,org_id)
    p=visible(org,m).filter(pk=property_id).first()
    if not p: raise NotFound()
    qs=p.units.all()
    q=request.query_params.get("q","").strip()[:100]
    if q: qs=qs.filter(Q(name__icontains=q)|Q(reference__icontains=q))
    return page(request,qs.order_by("name","id"),lambda u:{"id":u.pk,"name":u.name,"status":u.status,"rent_xof":u.rent_xof})

@never_cache
@api_view(["GET"])
def choices(request,org_id,kind):
    org,m=access(request,org_id);q=request.query_params.get("q","").strip()[:100]
    if kind=="tenants":
        qs=Client.objects.filter(organization=org,is_tenant=True,active=True)
        if not founder(org,m): qs=qs.filter(members=m)
        if q: qs=qs.filter(Q(first_name__icontains=q)|Q(last_name__icontains=q)|Q(company_name__icontains=q)|Q(reference__icontains=q))
        return page(request,qs.order_by("id"),lambda c:{"id":c.pk,"name":client_name(c),"reference":str(c.reference)})
    if kind=="properties":
        qs=visible(org,m)
        if q: qs=qs.filter(Q(name__icontains=q)|Q(city__icontains=q)|Q(district__icontains=q))
        return page(request,qs.order_by("name","id"),lambda p:{"id":p.pk,"name":p.name,"container":p.container,"status":p.status,"rent_xof":p.rent_xof,"city":p.city,"reference":str(p.reference)})
    raise NotFound()

def logo_value(f):
    if not f or not 12<=f.size<=256*1024:
        raise ValidationError("Logo JPEG ou PNG de 256 Kio maximum.")
    raw=f.read(256*1024+1)
    mime="image/png" if raw.startswith(b"\x89PNG\r\n\x1a\n") and raw.endswith(b"IEND\xaeB`\x82") else "image/jpeg" if raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9") else None
    if not mime or len(raw)>256*1024: raise ValidationError("Logo JPEG ou PNG requis.")
    return "data:"+mime+";base64,"+base64.b64encode(raw).decode("ascii")


def template_payload(request,org,partial=False):
    # Multipart carries JSON separately from the binary image; no global request limit change.
    if request.content_type.startswith("multipart/form-data"):
        try:
            raw=json.loads(request.data.get("payload",""))
        except (ValueError,TypeError):
            raise ValidationError("Données du modèle invalides.")
        if not isinstance(raw,dict): raise ValidationError("Données du modèle invalides.")
    else:
        raw=object_payload(request)
    serializer=TemplateInput(data=raw,partial=partial)
    serializer.is_valid(raise_exception=True)
    data=dict(serializer.validated_data)
    source=data.pop("copy_logo_from",None)
    remove=data.pop("remove_logo",False)
    f=request.FILES.get("file")
    if sum([bool(source),bool(remove),bool(f)])>1: raise ValidationError("Choisissez une seule action pour le logo.")
    if source is not None:
        if partial: raise ValidationError("Duplication réservée à la création.")
        data["logo"]=template_for(org,source,False).logo
    elif remove:
        data["logo"]=""
    elif f:
        if not rate_allowed(request,"lease-logo",str(request.user.pk),limit=20,window=3600):
            raise ValidationError("Trop de tentatives d’envoi de logo.")
        data["logo"]=logo_value(f)
    return data

@never_cache
@api_view(["GET","POST"])
def templates(request,org_id):
    if request.method=="GET":
        org,m=access(request,org_id);qs=ContractTemplate.objects.filter(organization=org)
        if not founder(org,m) or request.query_params.get("active")=="true": qs=qs.filter(active=True)
        q=request.query_params.get("q","").strip()[:100]
        if q: qs=qs.filter(name__icontains=q)
        return page(request,qs.order_by("name","id"),template_data)
    with transaction.atomic():
        org,m=access(request,org_id,write=True,lock=True)
        if not founder(org,m): raise PermissionDenied()
        ensure_capacity(org,"max_templates");d=template_payload(request,org)
        if org.contract_templates.filter(name__iexact=d["name"]).exists(): raise ValidationError("Nom de modèle déjà utilisé.")
        t=ContractTemplate.objects.create(organization=org,**d);audit(org,request.user,"lease.template_created",t.pk)
    return Response(template_data(t),status=201)

@never_cache
@api_view(["GET","PATCH"])
def template_detail(request,org_id,template_id):
    if request.method=="GET":
        org,m=access(request,org_id)
        if not founder(org,m): raise PermissionDenied()
        t=template_for(org,template_id,False)
        return Response({**template_data(t),"logo":t.logo})
    with transaction.atomic():
        org,m=access(request,org_id,write=True,lock=True)
        if not founder(org,m): raise PermissionDenied()
        t=template_for(org,template_id,False);d=template_payload(request,org,True)
        if "name" in d and org.contract_templates.exclude(pk=t.pk).filter(name__iexact=d["name"]).exists(): raise ValidationError("Nom de modèle déjà utilisé.")
        for k,v in d.items(): setattr(t,k,v)
        t.save();audit(org,request.user,"lease.template_updated",t.pk)
    return Response(template_data(t))

@never_cache
@api_view(["POST","DELETE"])
def logo(request,org_id,template_id):
    org,m=access(request,org_id,write=True)
    if not founder(org,m): raise PermissionDenied()
    value=""
    if request.method=="POST":
        if not rate_allowed(request,"lease-logo",str(request.user.pk),limit=20,window=3600): return Response({"detail":"Trop de tentatives."},status=429)
        f=request.FILES.get("file")
        if not f or not 12<=f.size<=256*1024: raise ValidationError("Logo JPEG ou PNG de 256 Kio maximum.")
        value=logo_value(f)
    with transaction.atomic():
        org,m=access(request,org_id,write=True,lock=True)
        if not founder(org,m): raise PermissionDenied()
        t=template_for(org,template_id,False);t.logo=value;t.save(update_fields=["logo"])
        audit(org,request.user,"lease.template_logo",t.pk)
    return Response(template_data(t))

@never_cache
@api_view(["GET"])
def print_contract(request,org_id,lease_id):
    org,m=access(request,org_id);l=find_lease(org,m,lease_id)
    return render_contract(request,org,l)

def render_contract(request,org,l):
    s=l.snapshot or snapshot(l,org)
    logo=s.get("logo","")
    image=format_html('<img class="logo" src="{}" alt="Logo">',logo) if logo.startswith(("data:image/png;base64,","data:image/jpeg;base64,")) else ""
    def amount(n): return f"{n:,}".replace(","," ")+" FCFA"
    def date(d): return d.strftime("%d/%m/%Y") if d else "Durée indéterminée"
    html=format_html("""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Contrat de location {}</title><style>
    @page {{size:A4 portrait;margin:18mm}} *{{box-sizing:border-box}} body{{font:14px system-ui,sans-serif;color:#172b26;margin:24px auto;max-width:780px;padding:20px}} header{{display:flex;align-items:center;gap:20px;border-bottom:2px solid #103d35;padding-bottom:16px}} .logo{{max-width:110px;max-height:85px;object-fit:contain}} h1{{font-size:24px;color:#103d35}} h2{{font-size:17px;border-bottom:1px solid #ddd;padding-bottom:5px}} p{{line-height:1.55;overflow-wrap:anywhere}} .text{{white-space:pre-wrap}} .contract-clauses p{{white-space:pre-wrap;margin:5px 0}} .contract-clauses h3{{font-size:15px;margin:12px 0 5px;break-after:avoid}} .signatures{{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;break-inside:avoid}} .signatures div{{border:1px solid #999;min-height:95px;padding:10px}} .note{{background:#eee;padding:10px}} @media print{{body{{margin:0;padding:0;max-width:none}}.note{{display:none}}}}
    </style></head><body><p class="note">Imprimer ou enregistrer en PDF : Ctrl+P (ou menu Imprimer du navigateur), format A4.</p><header>{}<div><strong>{}</strong><p>{}</p></div></header><h1>Contrat de location</h1><p>Référence : {} · Statut : {}</p><h2>1. Parties et bien loué</h2><p>Bailleur : {}<br>Locataire : {}<br>Adresse du locataire : {}<br>Bien : {} {}<br>Adresse du bien : {}</p><h2>2. Durée et conditions financières</h2><p>Début : {}<br>Fin : {}<br>Loyer mensuel : {}<br>Caution prévue : {}<br>Avance prévue : {}<br>Jour d’échéance : {}</p><p>Les montants ci-dessus ne constituent pas une preuve de paiement.</p><h2>3. Clauses et conditions particulières</h2><div class="contract-clauses">{}</div><p class="text">{}</p><p>{}</p><h2>4. Signatures manuscrites</h2><div class="signatures"><div>Bailleur / représentant</div><div>Locataire</div><div>Agence (si applicable)</div></div></body></html>""",
    l.reference,image,s["organization"],s.get("header",""),l.reference,l.get_status_display(),s["landlord"],s["tenant"],s.get("tenant_address",""),s["property"],s.get("unit") or "",s["address"],date(l.starts_on),date(l.ends_on),amount(l.rent_xof),amount(l.deposit_xof),amount(l.advance_xof),l.due_day,render_clauses(s.get("clauses","")),l.terms,("Motif de clôture : "+l.closed_reason) if l.closed_reason else "Fait à : ____________________  Le : ____________________")
    audit(org,request.user,"lease.printed",l.pk)
    response=HttpResponse(html,content_type="text/html; charset=utf-8")
    response["Content-Security-Policy"]="default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    response["X-Content-Type-Options"]="nosniff"
    return response
