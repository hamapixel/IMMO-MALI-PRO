import hashlib
from datetime import date, timedelta

from django.contrib.auth import get_user_model, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q, Count
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.permissions import AllowAny
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from accounts.security import rate_allowed
from organizations.models import Organization
from organizations.views import require_member, object_payload
from organizations.services import audit
from .models import Dossier, Evidence, PlatformAudit, Plan, Subscription
from .permissions import PlatformAdmin
from .entitlements import MODULES, LIMIT_FIELDS, used_seats, plan_for

User = get_user_model()
MAX_FILE = 2 * 1024 * 1024
MAX_DOCUMENTS = 6

def log(actor, action, target, details=None):
    PlatformAudit.objects.create(actor=actor, action=action, target=str(target), details=details or {})

def get_org(pk, lock=False):
    qs = Organization.objects.select_for_update() if lock else Organization.objects
    org = qs.filter(pk=pk).first()
    if not org:
        raise NotFound()
    return org

def get_dossier(org):
    return Dossier.objects.get_or_create(organization=org)[0]

def clean_text(data, key, limit, required=False):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value.strip()) > limit or (required and not value.strip()):
        raise ValidationError({"detail": "Champ invalide : " + key})
    return value.strip()

def integer(data, key, maximum):
    value = data.get(key)
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValidationError({"detail": "Valeur invalide : " + key})
    return value

def paginated(request, qs, serialize):
    try:
        page = max(1, min(100000, int(request.query_params.get("page", 1))))
    except (TypeError, ValueError):
        raise ValidationError({"detail": "Page invalide."})
    size = 12
    count = qs.count()
    page = min(page, max(1, (count+size-1)//size))
    return Response({"items": [serialize(x) for x in qs[(page-1)*size:page*size]], "count": count, "page": page, "pages": max(1,(count+size-1)//size)})

def user_data(u):
    return {"id": u.pk, "name": u.display_name or u.get_full_name() or u.username,
        "email": u.email, "phone": u.phone, "kind": "superadmin" if u.is_superuser else u.account_type,
        "active": u.is_active, "protected": u.is_superuser or u.is_staff, "mfa": u.mfa_enabled, "created_at": u.date_joined}

def plan_data(p):
    return {"id": p.pk, "name": p.name, "monthly_xof": p.monthly_xof, "annual_xof": p.annual_xof, "pricing_kind": p.pricing_kind, "published": p.published, "trial_days": p.trial_days, "active": p.active, "modules": p.modules, **{key:getattr(p,key) for key in LIMIT_FIELDS}}

def subscription_data(s):
    today = timezone.localdate()
    from math import ceil
    from payments.coverage import remaining_value
    credit = ceil(remaining_value(s.paid_periods, today)) if s.paid_periods is not None and s.starts_on <= today <= s.ends_on else None
    return {"remaining_paid_xof": credit, "plan_id": s.plan_id, "plan_name": s.plan.name, "billing": s.billing or None, "starts_on": s.starts_on, "ends_on": s.ends_on,
        "status": "scheduled" if s.starts_on > today else "expired" if s.ends_on < today else "active", "plan": plan_data(s.plan)}

def org_data(org):
    d = getattr(org, "verification", None)
    sub = getattr(org, "platform_subscription", None)
    return {"id": str(org.pk), "name": org.name, "kind": org.kind, "active": org.active,
        "created_at": org.created_at, "verification": d.status if d else "draft",
        "founder": user_data(org.founder), "subscription": subscription_data(sub) if sub else None}

def evidence_data(e):
    return {"id": e.pk, "label": e.label, "size": e.size, "created_at": e.created_at}

def dossier_data(d):
    return {"status": d.status, "address": d.address, "reference": d.reference, "reason": d.reason,
        "submitted_at": d.submitted_at, "reviewed_at": d.reviewed_at,
        "documents": [evidence_data(e) for e in d.documents.defer("data").order_by("id")]}

def editable(d):
    if d.status not in ("draft", "rejected"):
        raise ValidationError({"detail": "Ce dossier ne peut plus être modifié dans son état actuel."})

@never_cache
@api_view(["GET"])
@permission_classes([PlatformAdmin])
def dashboard(request):
    today = timezone.localdate()
    start = today-timedelta(days=6)
    counts = {r["day"]: r["total"] for r in User.objects.filter(date_joined__date__gte=start, date_joined__date__lte=today).annotate(day=TruncDate("date_joined")).values("day").annotate(total=Count("id"))}
    return Response({
        "agencies": Organization.objects.filter(kind="agency").count(),
        "owners": Organization.objects.filter(kind="owner").count(),
        "users": User.objects.count(),
        "active_organizations": Organization.objects.filter(active=True).count(),
        "pending": Dossier.objects.filter(status="submitted").count(),
        "verified": Dossier.objects.filter(status="approved").count(),
        "subscriptions": Subscription.objects.filter(starts_on__lte=today, ends_on__gte=today).count(),
        "signups": [{"date": str(start+timedelta(days=i)), "count": counts.get(start+timedelta(days=i),0)} for i in range(7)]
    })

@never_cache
@api_view(["GET"])
@permission_classes([PlatformAdmin])
def organizations(request):
    qs = Organization.objects.select_related("founder","verification","platform_subscription__plan").order_by("-created_at","id")
    kind = request.query_params.get("kind")
    if kind in ("agency","owner"):
        qs = qs.filter(kind=kind)
    if request.query_params.get("pending") == "1":
        qs = qs.filter(verification__status="submitted")
    search = request.query_params.get("q","").strip()[:100]
    if search:
        qs = qs.filter(Q(name__icontains=search)|Q(founder__email__icontains=search)|Q(founder__phone__icontains=search))
    return paginated(request,qs,org_data)

@never_cache
@api_view(["GET","PATCH"])
@permission_classes([PlatformAdmin])
def organization(request, org_id):
    if request.method == "GET":
        org = get_org(org_id)
        d = Dossier.objects.filter(organization=org).first()
        return Response({**org_data(org), "dossier": dossier_data(d) if d else None})
    data = object_payload(request)
    active = data.get("active")
    if type(active) is not bool:
        raise ValidationError({"detail": "Statut invalide."})
    reason = clean_text(data,"reason",500,True)
    with transaction.atomic():
        org = get_org(org_id,True)
        before = org.active
        org.active = active
        org.save(update_fields=["active"])
        log(request.user,"organization.status",org.pk,{"before":before,"after":active,"reason":reason})
        audit(org,request.user,"platform.organization_status",org.pk,{"active":active,"reason":reason})
    return Response(org_data(org))

@never_cache
@api_view(["GET"])
@permission_classes([PlatformAdmin])
def users(request):
    qs = User.objects.order_by("-date_joined","-pk")
    q = request.query_params.get("q","").strip()[:100]
    if q:
        qs = qs.filter(Q(display_name__icontains=q)|Q(email__icontains=q)|Q(phone__icontains=q)|Q(username__icontains=q))
    return paginated(request,qs,user_data)

@never_cache
@api_view(["PATCH"])
@permission_classes([PlatformAdmin])
def user_status(request,user_id):
    data = object_payload(request)
    active = data.get("active")
    if type(active) is not bool:
        raise ValidationError({"detail":"Statut invalide."})
    reason = clean_text(data,"reason",500,True)
    with transaction.atomic():
        u = User.objects.select_for_update().filter(pk=user_id).first()
        if not u:
            raise NotFound()
        if u.is_superuser or u.is_staff or u.pk == request.user.pk:
            raise PermissionDenied("Les comptes administrateurs sont protégés.")
        before = u.is_active
        if before != active:
            u.is_active = active
            u.auth_version += 1
            u.save(update_fields=["is_active","auth_version"])
            log(request.user,"user.status",u.pk,{"before":before,"after":active,"reason":reason})
    return Response(user_data(u))

@never_cache
@api_view(["GET","PATCH"])
def own_dossier(request,org_id):
    if request.method == "GET":
        org,_ = require_member(request,org_id,owner=True)
        d = Dossier.objects.filter(organization=org).first()
        return Response(dossier_data(d) if d else {"status":"draft","address":"","reference":"","reason":"","documents":[]})
    data = object_payload(request)
    with transaction.atomic():
        org,_ = require_member(request,org_id,owner=True,lock=True)
        d = get_dossier(org)
        editable(d)
        d.address = clean_text(data,"address",250,True)
        d.reference = clean_text(data,"reference",120)
        d.save(update_fields=["address","reference","updated_at"])
        audit(org,request.user,"verification.updated",org.pk)
    return Response(dossier_data(d))

@never_cache
@api_view(["POST"])
def upload_document(request,org_id):
    # Auth and ownership first. No public media URL.
    require_member(request,org_id,owner=True)
    if not rate_allowed(request,"verification-upload",str(request.user.pk),limit=20,window=3600):
        return Response({"detail":"Trop de tentatives."},status=429)
    file = request.FILES.get("file")
    label = clean_text(request.data,"label",100,True)
    if not file or file.size < 5 or file.size > MAX_FILE:
        raise ValidationError({"detail":"Choisissez un PDF de 2 Mo maximum."})
    raw = file.read(MAX_FILE+1)
    if len(raw)>MAX_FILE or not raw.startswith(b"%PDF-"):
        raise ValidationError({"detail":"Format PDF requis."})
    digest = hashlib.sha256(raw).hexdigest()
    with transaction.atomic():
        org,_ = require_member(request,org_id,owner=True,lock=True)
        d = get_dossier(org)
        editable(d)
        if d.documents.count() >= MAX_DOCUMENTS:
            raise ValidationError({"detail":"Six documents maximum par dossier."})
        if d.documents.filter(sha256=digest).exists():
            raise ValidationError({"detail":"Ce document est déjà présent."})
        e = Evidence.objects.create(dossier=d,label=label,data=raw,size=len(raw),sha256=digest)
        audit(org,request.user,"verification.document_added",e.pk)
    return Response(evidence_data(e),status=201)

@never_cache
@api_view(["DELETE"])
def delete_document(request,org_id,doc_id):
    with transaction.atomic():
        org,_ = require_member(request,org_id,owner=True,lock=True)
        d = Dossier.objects.filter(organization=org).first()
        if not d:
            raise NotFound()
        editable(d)
        e = d.documents.filter(pk=doc_id).first()
        if not e:
            raise NotFound()
        e.delete()
        audit(org,request.user,"verification.document_removed",doc_id)
    return Response(status=204)

def attachment(org_id,doc_id):
    e = Evidence.objects.filter(pk=doc_id,dossier__organization_id=org_id).first()
    if not e:
        raise NotFound()
    response = HttpResponse(bytes(e.data),content_type="application/octet-stream")
    response["Content-Disposition"] = 'attachment; filename="document-%s.pdf"' % e.pk
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response

@never_cache
@api_view(["GET"])
def own_document(request,org_id,doc_id):
    require_member(request,org_id,owner=True)
    return attachment(org_id,doc_id)

@never_cache
@api_view(["GET"])
@permission_classes([PlatformAdmin])
def admin_document(request,org_id,doc_id):
    # Download access is itself audited.
    if not Evidence.objects.filter(pk=doc_id,dossier__organization_id=org_id,dossier__status__in=["submitted","approved","rejected"]).exists():
        raise NotFound()
    response = attachment(org_id,doc_id)
    log(request.user,"verification.document_downloaded",org_id,{"document_id":doc_id})
    return response

@never_cache
@api_view(["POST"])
def submit_dossier(request,org_id):
    with transaction.atomic():
        org,_ = require_member(request,org_id,owner=True,lock=True)
        d = get_dossier(org)
        editable(d)
        if not d.address or not d.documents.exists():
            raise ValidationError({"detail":"Renseignez l’adresse et ajoutez au moins un document."})
        d.status = "submitted"
        d.submitted_at = timezone.now()
        d.reason = ""
        d.reviewed_at = None
        d.reviewer = None
        d.save()
        audit(org,request.user,"verification.submitted",org.pk)
    return Response(dossier_data(d))

@never_cache
@api_view(["POST"])
@permission_classes([PlatformAdmin])
def review_dossier(request,org_id):
    data = object_payload(request)
    decision = data.get("decision")
    if decision not in ("approved","rejected"):
        raise ValidationError({"detail":"Décision invalide."})
    reason = clean_text(data,"reason",500,True)
    with transaction.atomic():
        org = get_org(org_id,True)
        d = Dossier.objects.filter(organization=org,status="submitted").first()
        if not d:
            raise ValidationError({"detail":"Aucun dossier soumis à vérifier."})
        d.status = decision
        d.reason = reason
        d.reviewer = request.user
        d.reviewed_at = timezone.now()
        d.save()
        log(request.user,"verification.reviewed",org.pk,{"decision":decision,"reason":reason})
        audit(org,request.user,"verification.reviewed",org.pk,{"decision":decision,"reason":reason})
    return Response(dossier_data(d))

@never_cache
@api_view(["GET","POST"])
@permission_classes([PlatformAdmin])
def plans(request):
    if request.method == "GET":
        qs = Plan.objects.order_by("name","id")
        if request.query_params.get("active") == "1":
            qs = qs.filter(active=True)
        q = request.query_params.get("q","").strip()[:100]
        if q:
            qs = qs.filter(name__icontains=q)
        return paginated(request,qs,plan_data)
    data = object_payload(request)
    name = clean_text(data,"name",80,True)
    price = integer(data,"monthly_xof",100000000)
    days = integer(data,"trial_days",365)
    config = plan_config(data)
    config.update(pricing_config(data,price))
    with transaction.atomic():
        p,created = Plan.objects.get_or_create(name=name,defaults={"monthly_xof":price,"trial_days":days,**config})
        if not created:
            raise ValidationError({"detail":"Ce nom de formule existe déjà."})
        log(request.user,"plan.created",p.pk,plan_data(p))
    return Response(plan_data(p),status=201)

def pricing_config(data, price):
    kind = data.get("pricing_kind", "free" if price == 0 else "paid")
    annual = data.get("annual_xof")
    published = data.get("published", False)
    if kind not in ("free","paid","quote") or type(published) is not bool:
        raise ValidationError({"detail":"Type de formule invalide."})
    if annual is not None and (type(annual) is not int or not 0 <= annual <= 100000000):
        raise ValidationError({"detail":"Tarif annuel invalide."})
    if kind == "paid" and (price <= 0 or (annual is not None and annual <= 0)):
        raise ValidationError({"detail":"Une formule payante doit avoir des tarifs positifs."})
    if kind != "paid" and (price != 0 or annual not in (None,0)):
        raise ValidationError({"detail":"Les formules gratuites ou sur devis ne doivent pas comporter de tarif payant."})
    return {"pricing_kind":kind,"annual_xof":annual if kind == "paid" else None,"published":published}

def plan_config(data):
    # Missing fields retain legacy defaults on creation; explicit [] disables business modules.
    from .entitlements import default_modules
    modules = data.get("modules", default_modules())
    if not isinstance(modules,list) or any(not isinstance(x,str) or x not in MODULES for x in modules):
        raise ValidationError({"detail":"Modules invalides."})
    config = {"modules": sorted(set(modules))}
    for key in LIMIT_FIELDS:
        value = data.get(key)
        if value is not None and (type(value) is not int or not 0 <= value <= 1000000 or (key=="max_agencies" and value<1) or (key=="max_roles" and value<4)):
            raise ValidationError({"detail":"Limite invalide : "+key})
        config[key] = value
    return config

@never_cache
@api_view(["GET"])
@permission_classes([PlatformAdmin])
def plan_catalog(request):
    return Response({"modules":MODULES})

@never_cache
@api_view(["PATCH"])
@permission_classes([PlatformAdmin])
def plan_status(request,plan_id):
    data = object_payload(request)
    with transaction.atomic():
        p = Plan.objects.select_for_update().filter(pk=plan_id).first()
        if not p:
            raise NotFound()
        if set(data) <= {"active","published","reason"}:
            changes = {key:data[key] for key in ("active","published") if key in data}
            if not changes or any(type(value) is not bool for value in changes.values()):
                raise ValidationError({"detail":"Statut invalide."})
            for key,value in changes.items():
                setattr(p,key,value)
            p.save(update_fields=list(changes))
            log(request.user,"plan.status",p.pk,changes)
        elif set(data) <= {"monthly_xof","annual_xof","reason"} and "monthly_xof" in data:
            if p.pricing_kind != "paid":
                raise ValidationError({"detail":"Seules les formules payantes ont un tarif modifiable."})
            before = plan_data(p)
            price = integer(data,"monthly_xof",100000000)
            config = pricing_config({"pricing_kind":p.pricing_kind,"annual_xof":data.get("annual_xof",p.annual_xof),"published":p.published},price)
            p.monthly_xof = price
            p.annual_xof = config["annual_xof"]
            p.save(update_fields=["monthly_xof","annual_xof"])
            log(request.user,"plan.updated",p.pk,{"before":before,"after":plan_data(p),"scope":"future_quotes","reason":clean_text(data,"reason",500)})
        else:
            if Subscription.objects.filter(plan=p).exists():
                raise ValidationError({"detail":"Cette formule est attribuée. Créez une nouvelle formule pour modifier ses conditions."})
            name = clean_text(data,"name",80,True)
            if Plan.objects.exclude(pk=p.pk).filter(name=name).exists():
                raise ValidationError({"detail":"Ce nom de formule existe déjà."})
            before = plan_data(p)
            p.name = name
            p.monthly_xof = integer(data,"monthly_xof",100000000)
            p.trial_days = integer(data,"trial_days",365)
            for key,value in {**plan_config(data),**pricing_config(data,p.monthly_xof)}.items():
                setattr(p,key,value)
            p.save()
            log(request.user,"plan.updated",p.pk,{"before":before,"after":plan_data(p)})
    return Response(plan_data(p))

@never_cache
@api_view(["POST"])
@permission_classes([PlatformAdmin])
def assign_subscription(request,org_id):
    data = object_payload(request)
    plan_id = integer(data,"plan_id",9223372036854775807)
    reason = clean_text(data,"reason",500,True)
    try:
        starts = date.fromisoformat(clean_text(data,"starts_on",10,True))
        ends = date.fromisoformat(clean_text(data,"ends_on",10,True))
    except ValueError:
        raise ValidationError({"detail":"Dates invalides."})
    if ends < starts:
        raise ValidationError({"detail":"La date de fin doit suivre le début."})
    with transaction.atomic():
        org = get_org(org_id,True)
        p = Plan.objects.select_for_update().filter(pk=plan_id,active=True).first()
        if not p:
            raise ValidationError({"detail":"Formule indisponible."})
        if p.max_agents is not None and used_seats(org) > p.max_agents:
            raise ValidationError({"detail":"La formule ne couvre pas les collaborateurs actifs et invitations en cours. Réduisez leur nombre avant attribution."})
        if p.max_roles is not None and org.roles.count() > p.max_roles:
            raise ValidationError({"detail":"La formule ne couvre pas les rôles existants."})
        from clients.services import usage
        counts = usage(org)
        for key in ("max_agencies","max_properties","max_clients","max_contracts","max_documents","max_leases","max_templates","max_parcels","max_lots","max_listings"):
            limit = getattr(p,key)
            if limit is not None and counts[key] > limit:
                raise ValidationError({"detail":"La formule ne couvre pas les capacités métier déjà utilisées."})
        s,created = Subscription.objects.update_or_create(organization=org,defaults={"plan":p,"billing":"","paid_periods":[],"starts_on":starts,"ends_on":ends})
        log(request.user,"subscription.assigned",org.pk,{"plan":p.pk,"starts_on":str(starts),"ends_on":str(ends),"reason":reason})
        audit(org,request.user,"subscription.assigned",org.pk,{"plan":p.name,"starts_on":str(starts),"ends_on":str(ends)})
        from notifications.services import owner_notice
        owner_notice(org,f"subscription:{s.pk}:{p.pk}:{starts}:{ends}","subscription","Abonnement mis à jour",f"Votre formule {p.name} est attribuée du {starts:%d/%m/%Y} au {ends:%d/%m/%Y}.")
    return Response(subscription_data(s))

@never_cache
@api_view(["GET"])
@permission_classes([PlatformAdmin])
def audit_list(request):
    qs = PlatformAudit.objects.select_related("actor").all()
    q = request.query_params.get("q","").strip()[:100]
    if q:
        qs = qs.filter(Q(action__icontains=q)|Q(target__icontains=q)|Q(actor__username__icontains=q))
    return paginated(request,qs,lambda a: {"id":a.pk,"actor":a.actor.display_name or a.actor.username,"action":a.action,"target":a.target,"details":a.details,"created_at":a.created_at})

@never_cache
@api_view(["GET","PATCH"])
@permission_classes([PlatformAdmin])
def profile(request):
    if request.method == "GET":
        return Response(user_data(request.user))
    name = clean_text(object_payload(request),"name",150,True)
    with transaction.atomic():
        u = User.objects.select_for_update().get(pk=request.user.pk)
        u.display_name = name
        u.save(update_fields=["display_name"])
        log(u,"profile.updated",u.pk)
    return Response(user_data(u))

@never_cache
@api_view(["POST"])
@permission_classes([PlatformAdmin])
def change_password(request):
    data = object_payload(request)
    current = data.get("current_password")
    if not isinstance(current,str) or not 1 <= len(current) <= 128:
        raise ValidationError({"detail":"Mot de passe actuel invalide."})
    new = data.get("password")
    if not isinstance(new,str) or len(new)>128:
        raise ValidationError({"detail":"Mot de passe invalide."})
    if not rate_allowed(request,"admin-password",str(request.user.pk),limit=5):
        return Response({"detail":"Trop de tentatives."},status=429)
    with transaction.atomic():
        u = User.objects.select_for_update().get(pk=request.user.pk)
        if not u.check_password(current):
            raise ValidationError({"detail":"Mot de passe actuel incorrect."})
        try:
            validate_password(new,u)
        except DjangoValidationError as exc:
            raise ValidationError({"detail":" ".join(exc.messages)})
        u.set_password(new)
        u.save(update_fields=["password"])
        log(u,"profile.password_changed",u.pk)
    logout(request)
    return Response({"state":"anonymous"})

@never_cache
@api_view(["GET"])
def own_plan(request,org_id):
    org,_ = require_member(request,org_id,owner=True)
    p = plan_for(org)
    s = Subscription.objects.select_related("plan").filter(organization=org).first()
    from clients.services import usage
    return Response({"subscription":subscription_data(s) if s else None,"effective_plan":plan_data(p) if p else None,"used_agents":used_seats(org),"used_roles":org.roles.count(), "usage": usage(org)})

@never_cache
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def public_plans(request):
    # Only explicitly published, active commercial offers; no customer or subscription data.
    qs = Plan.objects.filter(active=True,published=True).order_by("monthly_xof","name","id")
    return paginated(request,qs,plan_data)
