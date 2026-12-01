import hashlib
from datetime import timedelta
from django.http import HttpResponse
from accounts.security import rate_allowed
from django.db import transaction,IntegrityError
from django.db.models import Q,Count
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound,PermissionDenied,ValidationError
from rest_framework.response import Response
from organizations.services import audit,permission_codes
from properties.views import checked,founder,visible,page,parse
from properties.models import Branch,Unit
from clients.models import Client
from clients.views import name as client_name,client_queryset
from clients.services import ensure_capacity
from cashbook.models import ManualOperation
from cashbook.exports import excel_table
from payouts.exports import html_response
from .models import WorkItem,Provider,ExpenseLink,Evidence

PERMS={"task":"task.manage","prospect":"prospect.manage","visit":"visit.manage","maintenance":"maintenance.manage"}
STATES={"task":{"open":"À faire","in_progress":"En cours","done":"Terminée","cancelled":"Annulée"},"prospect":{"open":"Nouveau","contacted":"Contacté","qualified":"Qualifié","converted":"Converti","lost":"Perdu"},"visit":{"open":"Programmée","done":"Effectuée","cancelled":"Annulée"},"maintenance":{"open":"Signalée","in_progress":"En intervention","resolved":"À contrôler","done":"Clôturée","cancelled":"Annulée"}}
NEXT={"task":{"open":["in_progress","done","cancelled"],"in_progress":["open","done","cancelled"]},"prospect":{"open":["contacted","qualified","lost"],"contacted":["qualified","lost"],"qualified":["contacted","lost"]},"visit":{"open":["done","cancelled"]},"maintenance":{"open":["in_progress","cancelled"],"in_progress":["resolved","cancelled"],"resolved":["in_progress","done"]}}
FINAL={"done","cancelled","converted","lost"}

class Input(serializers.Serializer):
    request_key=serializers.UUIDField()
    branch_id=serializers.IntegerField(min_value=1)
    property_id=serializers.IntegerField(min_value=1,allow_null=True,default=None)
    unit_id=serializers.IntegerField(min_value=1,allow_null=True,default=None)
    assignee_id=serializers.IntegerField(min_value=1,allow_null=True,default=None)
    provider_id=serializers.IntegerField(min_value=1,allow_null=True,default=None)
    prospect_id=serializers.IntegerField(min_value=1,allow_null=True,default=None)
    title=serializers.CharField(max_length=150)
    description=serializers.CharField(max_length=3000,allow_blank=True,default="")
    contact_first_name=serializers.CharField(max_length=100,allow_blank=True,default="")
    contact_last_name=serializers.CharField(max_length=100,allow_blank=True,default="")
    phone=serializers.RegexField(r"^\+?[0-9 ()-]{5,23}$",allow_blank=True,default="")
    email=serializers.EmailField(allow_blank=True,default="")
    interest=serializers.ChoiceField(choices=["rent","buy"],allow_blank=True,default="")
    budget_xof=serializers.IntegerField(min_value=0,max_value=10**12,default=0)
    estimate_xof=serializers.IntegerField(min_value=0,max_value=10**12,default=0)
    priority=serializers.ChoiceField(choices=["normal","high","urgent"],default="normal")
    due_at=serializers.DateTimeField(allow_null=True,default=None)

class Transition(serializers.Serializer):
    state=serializers.CharField(max_length=16)
    result=serializers.CharField(max_length=3000)

class Conversion(serializers.Serializer):
    role=serializers.ChoiceField(choices=["tenant","buyer"])
    client_id=serializers.IntegerField(min_value=1,allow_null=True,default=None)
    confirmed=serializers.BooleanField()

class ProviderInput(serializers.Serializer):
    name=serializers.CharField(max_length=150)
    trade=serializers.CharField(max_length=100)
    phone=serializers.RegexField(r"^\+?[0-9 ()-]{5,23}$",allow_blank=True,default="")
    active=serializers.BooleanField(default=True)

class ExpenseInput(serializers.Serializer):
    expense_id=serializers.IntegerField(min_value=1)
    confirmed=serializers.BooleanField()

def access(request,org_id,kind,lock=False):
    if kind not in PERMS: raise NotFound()
    return checked(request,org_id,PERMS[kind],lock=lock)

def branches(org,m,active=False):
    qs=Branch.objects.filter(organization=org)
    if not founder(org,m): qs=qs.filter(members=m)
    return qs.filter(active=True) if active else qs

def scope(org,m,kind):
    qs=WorkItem.objects.filter(organization=org,kind=kind)
    if not founder(org,m):
        qs=qs.filter(branch__in=branches(org,m),assignee=m).filter(Q(property__isnull=True)|Q(property__members=m)).distinct()
        if kind=="visit": qs=qs.filter(Q(prospect__isnull=True)|Q(prospect__assignee=m))
    return qs

def find(org,m,kind,pk):
    o=scope(org,m,kind).filter(pk=pk).first()
    if not o: raise NotFound()
    return o

def member_name(m): return m.user.display_name or m.user.get_full_name() or m.user.username
def provider_data(p): return {"id":p.pk,"name":p.name,"trade":p.trade,"phone":p.phone,"active":p.active}
def cost(o):
    return sum(x.expense.amount for x in o.expenses.select_related("expense") if x.expense.state=="posted")
def data(o):
    return {"id":o.pk,"reference":str(o.reference),"kind":o.kind,"title":o.title,"description":o.description,"branch_id":o.branch_id,"branch":o.branch.name,"property_id":o.property_id,"property":o.property.name if o.property_id else "", "unit_id":o.unit_id,"unit":o.unit.name if o.unit_id else "", "assignee_id":o.assignee_id,"assignee":member_name(o.assignee) if o.assignee_id else "","provider_id":o.provider_id,"provider":o.provider.name if o.provider_id else "", "prospect_id":o.prospect_id,"prospect":o.prospect.title if o.prospect_id else "", "client_id":o.client_id,"client_reference":str(o.client.reference) if o.client_id else "","conversion_role":o.conversion_role,"contact_first_name":o.contact_first_name,"contact_last_name":o.contact_last_name,"phone":o.phone,"email":o.email,"interest":o.interest,"budget_xof":o.budget_xof,"estimate_xof":o.estimate_xof,"actual_xof":cost(o) if o.kind=="maintenance" else 0,"priority":o.priority,"state":o.state,"state_label":STATES[o.kind][o.state],"due_at":o.due_at,"result":o.result,"created_at":o.created_at,"updated_at":o.updated_at,"closed_at":o.closed_at}
def filtered(request,org,m,kind):
    qs=scope(org,m,kind)
    q=request.query_params.get("q","").strip()[:100]
    if q: qs=qs.filter(Q(title__icontains=q)|Q(description__icontains=q)|Q(phone__icontains=q)|Q(property__name__icontains=q)|Q(contact_first_name__icontains=q)|Q(contact_last_name__icontains=q)|Q(reference__icontains=q))
    state=request.query_params.get("state","")
    if state:
        if state not in STATES[kind]: raise ValidationError("Statut invalide.")
        qs=qs.filter(state=state)
    for field in ("branch","assignee"):
        value=request.query_params.get(field,"")
        if value:
            try: pk=int(value)
            except ValueError: raise ValidationError("Filtre invalide.")
            qs=qs.filter(**{field+"_id":pk})
    return qs

def apply(org,m,kind,o,d):
    b=branches(org,m,True).filter(pk=d["branch_id"]).first()
    if not b: raise NotFound()
    p=None;u=None;a=None;v=None;pr=None
    if d["property_id"]:
        if "property.view" not in permission_codes(m): raise PermissionDenied()
        p=visible(org,m).filter(pk=d["property_id"],branch=b).first()
        if not p: raise NotFound()
    if d["unit_id"]:
        u=Unit.objects.filter(pk=d["unit_id"],property=p).first() if p else None
        if not u: raise NotFound()
    if d["assignee_id"]:
        a=org.memberships.filter(pk=d["assignee_id"],active=True,user__is_active=True).select_related("user","organization").first()
        if not a or not founder(org,m) and a.pk!=m.pk: raise NotFound()
    elif not founder(org,m): a=m
    if a:
        if PERMS[kind] not in permission_codes(a): raise ValidationError("Le collaborateur ne possède pas la permission requise.")
        if not founder(org,a) and (not b.members.filter(pk=a.pk).exists() or p and not p.members.filter(pk=a.pk).exists()):
            raise ValidationError("Le collaborateur doit être affecté à cette succursale et à ce bien.")
    if d["provider_id"]:
        v=Provider.objects.filter(pk=d["provider_id"],organization=org,active=True).first()
        if not v or kind!="maintenance": raise ValidationError("Prestataire invalide.")
    if d["prospect_id"]:
        if kind!="visit" or "prospect.manage" not in permission_codes(m): raise PermissionDenied()
        pr=scope(org,m,"prospect").filter(pk=d["prospect_id"],branch=b).exclude(state="lost").first()
        if not pr or not founder(org,m) and pr.assignee_id!=a.pk: raise NotFound()
        if a and not founder(org,a) and (pr.assignee_id!=a.pk or "prospect.manage" not in permission_codes(a)): raise ValidationError("Le prospect doit être accessible à l’agent de visite.")
    if kind=="prospect" and (not d["contact_first_name"] or not d["contact_last_name"] or not (d["phone"] or d["email"]) or not d["interest"]): raise ValidationError("Nom, prénom, contact et besoin obligatoires.")
    if kind!="prospect" and any(d[k] for k in ("contact_first_name","contact_last_name","phone","email","interest","budget_xof")): raise ValidationError("Coordonnées réservées aux prospects.")
    if kind!="maintenance" and d["estimate_xof"]: raise ValidationError("Estimation réservée à la maintenance.")
    if kind=="maintenance" and not p: raise ValidationError("Bien obligatoire pour une intervention.")
    if kind=="maintenance" and (p.status=="sold" or u and u.status=="sold"): raise ValidationError("Bien vendu : intervention non autorisée.")
    if kind=="visit":
        if not p or not pr or not a or not d["due_at"] or d["due_at"]<=timezone.now(): raise ValidationError("Bien, prospect, agent et rendez-vous futur obligatoires.")
        if p.status in ("sold","sale_locked","inactive","maintenance") or u and u.status in ("sold","sale_locked","inactive","maintenance"): raise ValidationError("Bien indisponible pour une visite.")
        overlap=WorkItem.objects.filter(organization=org,kind="visit",state="open",due_at__gt=d["due_at"]-timedelta(hours=1),due_at__lt=d["due_at"]+timedelta(hours=1)).exclude(pk=o.pk)
        if overlap.filter(Q(assignee=a)|Q(property=p)).exists(): raise ValidationError("Créneau déjà occupé (durée indicative : une heure).")
    if o.pk and hasattr(o,'portal_request') and (o.branch_id!=b.pk or o.property_id!=d['property_id'] or o.unit_id!=d['unit_id']): raise ValidationError("Le logement d’un signalement locataire ne peut pas être modifié.")
    if o.pk and o.expenses.exists() and (o.branch_id!=b.pk or o.property_id!=d["property_id"] or o.unit_id!=d["unit_id"]): raise ValidationError("Dossier protégé par ses dépenses.")
    if o.pk and kind=="prospect" and o.visits.filter(state="open").exists() and (o.branch_id!=b.pk or o.assignee_id!=(a.pk if a else None)): raise ValidationError("Terminez les visites avant de modifier l’affectation du prospect.")
    o.branch=b;o.property=p;o.unit=u;o.assignee=a;o.provider=v;o.prospect=pr
    for k in ("title","description","contact_first_name","contact_last_name","phone","email","interest","budget_xof","estimate_xof","priority","due_at"): setattr(o,k,d[k])

@never_cache
@api_view(["GET","POST"])
def items(request,org_id,kind):
    if request.method=="GET":
        org,m=access(request,org_id,kind)
        return page(request,filtered(request,org,m,kind).order_by("-created_at","-pk"),data)
    d=parse(Input,request)
    with transaction.atomic():
        org,m=access(request,org_id,kind,True)
        old=scope(org,m,kind).filter(request_key=d["request_key"]).first()
        if old: raise ValidationError("Cette création a déjà été enregistrée. Actualisez la liste.")
        o=WorkItem(organization=org,kind=kind,request_key=d["request_key"],actor=request.user)
        apply(org,m,kind,o,d)
        try:
            with transaction.atomic(): o.save()
        except IntegrityError: raise ValidationError("Création déjà enregistrée.")
        audit(org,request.user,"operations.created",o.pk,{"kind":kind})
    return Response(data(o),status=201)

@never_cache
@api_view(["GET","PATCH"])
def detail(request,org_id,kind,pk):
    if request.method=="GET":
        org,m=access(request,org_id,kind)
        return Response(data(find(org,m,kind,pk)))
    d=parse(Input,request,True);d.pop("request_key",None)
    with transaction.atomic():
        org,m=access(request,org_id,kind,True);o=find(org,m,kind,pk)
        if o.state in FINAL: raise ValidationError("Dossier clôturé.")
        if kind=="visit" and o.state!="open": raise ValidationError("Visite clôturée.")
        old={k:getattr(o,k) for k in ("branch_id","property_id","unit_id","assignee_id","provider_id","prospect_id","title","description","contact_first_name","contact_last_name","phone","email","interest","budget_xof","estimate_xof","priority","due_at")}
        apply(org,m,kind,o,{**old,**d});o.save()
        audit(org,request.user,"operations.updated",o.pk,{"kind":kind})
    return Response(data(o))

@never_cache
@api_view(["POST"])
def transition(request,org_id,kind,pk):
    d=parse(Transition,request)
    with transaction.atomic():
        org,m=access(request,org_id,kind,True);o=find(org,m,kind,pk)
        if d["state"] not in NEXT[kind].get(o.state,[]): raise ValidationError("Transition non autorisée.")
        if kind=="maintenance" and d["state"] in ("done","cancelled") and not founder(org,m): raise PermissionDenied("Validation réservée au directeur.")
        if kind=="maintenance" and d["state"]=="cancelled" and cost(o): raise ValidationError("Une dépense validée est liée à cette intervention.")
        if kind=="prospect" and d["state"]=="lost" and o.visits.filter(state="open").exists(): raise ValidationError("Clôturez les visites programmées.")
        old=o.state;o.state=d["state"];o.result=d["result"];o.closed_at=timezone.now() if o.state in FINAL else None;o.save()
        audit(org,request.user,"operations.transition",o.pk,{"kind":kind,"from":old,"to":o.state,"result":o.result})
    return Response(data(o))

@never_cache
@api_view(["POST"])
def convert(request,org_id,pk):
    d=parse(Conversion,request)
    with transaction.atomic():
        org,m=access(request,org_id,"prospect",True);o=find(org,m,"prospect",pk)
        role=d["role"];code="tenant.manage" if role=="tenant" else "land.manage"
        if not founder(org,m) or code not in permission_codes(m): raise PermissionDenied()
        if not d["confirmed"] or o.state!="qualified" or role!=("tenant" if o.interest=="rent" else "buyer"): raise ValidationError("Prospect qualifié et relation correspondant au besoin requis.")
        if d["client_id"]:
            c=Client.objects.filter(organization=org,pk=d["client_id"],active=True,**{"is_"+role:True}).first()
            if not c: raise ValidationError("Sélectionnez une fiche active portant déjà cette relation.")
        else:
            matches=Client.objects.filter(organization=org,kind="person",first_name__iexact=o.contact_first_name,last_name__iexact=o.contact_last_name)
            if o.phone and matches.filter(phone=o.phone).exists() or o.email and matches.filter(email__iexact=o.email).exists(): raise ValidationError("Une fiche de même nom et contact existe déjà. Vérifiez le registre avant de poursuivre.")
            ensure_capacity(org,"max_clients")
            c=Client.objects.create(organization=org,first_name=o.contact_first_name,last_name=o.contact_last_name,phone=o.phone,email=o.email,**{"is_"+role:True})
            audit(org,request.user,"client.created",c.pk,{"role":role,"prospect":o.pk})
        o.client=c;o.conversion_role=role;o.state="converted";o.closed_at=timezone.now();o.save()
        audit(org,request.user,"operations.converted",o.pk,{"client":c.pk,"role":role})
    return Response(data(o))

@never_cache
@api_view(["GET","POST"])
def providers(request,org_id):
    if request.method=="GET":
        org,m=access(request,org_id,"maintenance")
        qs=Provider.objects.filter(organization=org)
        if not founder(org,m): qs=qs.filter(active=True)
        q=request.query_params.get("q","").strip()[:100]
        if q: qs=qs.filter(Q(name__icontains=q)|Q(trade__icontains=q))
        return page(request,qs.order_by("name","pk"),provider_data)
    d=parse(ProviderInput,request)
    with transaction.atomic():
        org,m=access(request,org_id,"maintenance",True)
        if not founder(org,m): raise PermissionDenied()
        try:
            with transaction.atomic(): p=Provider.objects.create(organization=org,**d)
        except IntegrityError: raise ValidationError("Ce prestataire existe déjà.")
        audit(org,request.user,"operations.provider_created",p.pk)
    return Response(provider_data(p),status=201)

@never_cache
@api_view(["PATCH"])
def provider_detail(request,org_id,pk):
    d=parse(ProviderInput,request,True)
    with transaction.atomic():
        org,m=access(request,org_id,"maintenance",True)
        if not founder(org,m): raise PermissionDenied()
        p=Provider.objects.filter(organization=org,pk=pk).first()
        if not p: raise NotFound()
        if d.get("active") is False and p.work_items.exclude(state__in=FINAL).exists(): raise ValidationError("Terminez les interventions avant désactivation.")
        for k,v in d.items(): setattr(p,k,v)
        try:
            with transaction.atomic(): p.save()
        except IntegrityError: raise ValidationError("Ce prestataire existe déjà.")
        audit(org,request.user,"operations.provider_updated",p.pk)
    return Response(provider_data(p))

@never_cache
@api_view(["GET"])
def context(request,org_id,kind):
    org,m=access(request,org_id,kind)
    return Response({"branches":[{"id":b.pk,"label":b.name} for b in branches(org,m,True).order_by("name")],"self_id":m.pk,"owner":founder(org,m)})

@never_cache
@api_view(["GET"])
def choices(request,org_id,kind,choice):
    org,m=access(request,org_id,kind)
    q=request.query_params.get("q","").strip()[:100]
    try: bid=int(request.query_params.get("branch","0"));pid=int(request.query_params.get("property","0"))
    except ValueError: raise ValidationError("Filtre invalide.")
    b=branches(org,m,True).filter(pk=bid).first()
    if not b: raise NotFound()
    if choice=="properties":
        if "property.view" not in permission_codes(m): raise PermissionDenied()
        qs=visible(org,m).filter(branch=b)
        if q: qs=qs.filter(name__icontains=q)
        return page(request,qs.order_by("name","pk"),lambda p:{"id":p.pk,"label":p.name+" · "+str(p.reference)[:8]})
    if choice=="units":
        if "property.view" not in permission_codes(m): raise PermissionDenied()
        qs=Unit.objects.filter(property__in=visible(org,m).filter(branch=b,pk=pid))
        if q: qs=qs.filter(name__icontains=q)
        return page(request,qs.order_by("name","pk"),lambda u:{"id":u.pk,"label":u.name})
    if choice=="members":
        qs=org.memberships.filter(active=True,user__is_active=True)
        if not founder(org,m): qs=qs.filter(pk=m.pk)
        qs=qs.filter(Q(user_id=org.founder_id)|Q(pk__in=b.members.values("pk")))
        if pid: qs=qs.filter(Q(user_id=org.founder_id)|Q(pk__in=visible(org,m).filter(pk=pid,branch=b).values("members")))
        if q: qs=qs.filter(Q(user__display_name__icontains=q)|Q(user__username__icontains=q))
        return page(request,qs.select_related("user").order_by("user__display_name","pk"),lambda a:{"id":a.pk,"label":member_name(a)})
    if choice=="prospects" and kind=="visit":
        if "prospect.manage" not in permission_codes(m): raise PermissionDenied()
        qs=scope(org,m,"prospect").filter(branch=b).exclude(state="lost")
        if q: qs=qs.filter(Q(title__icontains=q)|Q(contact_last_name__icontains=q))
        return page(request,qs.order_by("title","pk"),lambda a:{"id":a.pk,"label":a.title})
    if choice=="providers" and kind=="maintenance":
        qs=Provider.objects.filter(organization=org,active=True)
        if q: qs=qs.filter(Q(name__icontains=q)|Q(trade__icontains=q))
        return page(request,qs.order_by("name","pk"),lambda a:{"id":a.pk,"label":a.name+" · "+a.trade})
    if choice=="expenses" and kind=="maintenance":
        if not founder(org,m) or not {"cash.view","expense.approve"}.issubset(permission_codes(m)): raise PermissionDenied()
        qs=ManualOperation.objects.filter(branch=b,kind="expense",category="maintenance",state="posted",maintenance_link__isnull=True)
        if q: qs=qs.filter(Q(note__icontains=q)|Q(reference__icontains=q))
        return page(request,qs.order_by("-created_at","pk"),lambda a:{"id":a.pk,"label":a.note+" · "+str(a.amount)+" FCFA"})
    raise NotFound()

@never_cache
@api_view(["GET","POST"])
def expenses(request,org_id,pk):
    if request.method=="GET":
        org,m=access(request,org_id,"maintenance");o=find(org,m,"maintenance",pk)
        return Response([{"id":x.pk,"reference":str(x.expense.reference),"amount":x.expense.amount,"state":x.expense.state,"note":x.expense.note} for x in o.expenses.select_related("expense").order_by("pk")])
    d=parse(ExpenseInput,request)
    with transaction.atomic():
        org,m=access(request,org_id,"maintenance",True);o=find(org,m,"maintenance",pk)
        if not founder(org,m) or not {"cash.view","expense.approve"}.issubset(permission_codes(m)): raise PermissionDenied()
        if not d["confirmed"] or o.state=="cancelled": raise ValidationError("Confirmation requise ou intervention annulée.")
        e=ManualOperation.objects.filter(pk=d["expense_id"],branch=o.branch,kind="expense",category="maintenance",state="posted").first()
        if not e: raise NotFound()
        old=ExpenseLink.objects.filter(expense=e).first()
        if old:
            if old.work_id==o.pk: return Response(data(o))
            raise ValidationError("Dépense déjà rattachée.")
        ExpenseLink.objects.create(work=o,expense=e,actor=request.user)
        audit(org,request.user,"operations.expense_linked",o.pk,{"expense":e.pk})
    return Response(data(o))

@never_cache
@api_view(["GET"])
def overview(request,org_id,kind):
    org,m=access(request,org_id,kind)
    qs=filtered(request,org,m,kind)
    counts={r["state"]:r["n"] for r in qs.values("state").annotate(n=Count("id"))}
    return Response({"total":sum(counts.values()),"counts":counts,"overdue":qs.exclude(state__in=FINAL).filter(due_at__lt=timezone.now()).count(),"done":sum(counts.get(x,0) for x in ("done","converted")),"actual_xof":sum(cost(o) for o in qs) if kind=="maintenance" else 0})

@never_cache
@api_view(["GET"])
def report(request,org_id,kind):
    org,m=access(request,org_id,kind)
    qs=filtered(request,org,m,kind).order_by("-created_at","pk")
    if qs.count()>10000: raise ValidationError("Réduisez les filtres.")
    headers=["Référence","Intitulé","Agence","Bien","Responsable","Statut","Échéance","Estimation (F)","Coût validé (F)"]
    rows=[[str(o.reference),o.title,o.branch.name,o.property.name if o.property_id else "",member_name(o.assignee) if o.assignee_id else "",STATES[kind][o.state],str(timezone.localtime(o.due_at)) if o.due_at else "",o.estimate_xof,cost(o) if kind=="maintenance" else 0] for o in qs]
    audit(org,request.user,"operations.exported",org.pk,{"kind":kind})
    if request.query_params.get("export")=="xlsx": return excel_table([[org.name+" — Activités"],headers]+rows,"activites.xlsx")
    return html_response(org.name+" — Activités",str(len(rows))+" dossier(s)",headers,rows,"Coûts issus uniquement des dépenses validées rattachées.","landscape")

def evidence_data(e): return {"id":e.pk,"label":e.label,"mime":e.mime,"size":e.size,"created_at":e.created_at}
@never_cache
@api_view(["GET","POST"])
def evidence(request,org_id,pk):
    org,m=access(request,org_id,"maintenance");o=find(org,m,"maintenance",pk)
    if request.method=="GET":
        return Response([evidence_data(e) for e in o.evidence.defer("data").order_by("pk")])
    if not rate_allowed(request,"maintenance-evidence",str(request.user.pk),limit=40,window=3600): return Response({"detail":"Trop de tentatives."},status=429)
    f=request.FILES.get("file");label=request.data.get("label")
    limit=2*1024*1024
    if not f or not 5<=f.size<=limit or not isinstance(label,str) or not 1<=len(label.strip())<=100: raise ValidationError("Fichier de 2 Mio maximum et libellé obligatoire.")
    raw=f.read(limit+1)
    mime="image/png" if raw.startswith(b"\x89PNG\r\n\x1a\n") and raw.endswith(b"IEND\xaeB\x60\x82") else "image/jpeg" if raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9") else "application/pdf" if raw.startswith(b"%PDF-") else None
    if not mime or len(raw)>limit: raise ValidationError("Formats JPEG, PNG et PDF uniquement.")
    digest=hashlib.sha256(raw).hexdigest()
    with transaction.atomic():
        org,m=access(request,org_id,"maintenance",True);o=find(org,m,"maintenance",pk)
        if o.state in FINAL: raise ValidationError("Dossier clôturé.")
        ensure_capacity(org,"max_documents")
        if o.evidence.count()>=6 or o.evidence.filter(sha256=digest).exists(): raise ValidationError("Document déjà présent ou limite de six fichiers atteinte.")
        e=Evidence.objects.create(work=o,label=label.strip(),data=raw,mime=mime,size=len(raw),sha256=digest,actor=request.user)
        audit(org,request.user,"operations.evidence_added",o.pk,{"evidence":e.pk})
    return Response(evidence_data(e),status=201)

@never_cache
@api_view(["GET"])
def evidence_file(request,org_id,pk,evidence_id):
    org,m=access(request,org_id,"maintenance");o=find(org,m,"maintenance",pk)
    e=o.evidence.filter(pk=evidence_id).first()
    if not e: raise NotFound()
    extension={"image/jpeg":"jpg","image/png":"png","application/pdf":"pdf"}[e.mime]
    r=HttpResponse(bytes(e.data),content_type=e.mime)
    r["Content-Disposition"]=f'attachment; filename="justificatif-{e.pk}.{extension}"'
    r["X-Content-Type-Options"]="nosniff";r["Content-Security-Policy"]="sandbox; default-src 'none'"
    audit(org,request.user,"operations.evidence_downloaded",o.pk,{"evidence":e.pk})
    return r

@never_cache
@api_view(["GET"])
def performance(request,org_id,kind):
    org,m=access(request,org_id,kind)
    if not founder(org,m): raise PermissionDenied()
    qs=filtered(request,org,m,kind)
    rows=qs.values("assignee_id","assignee__user__display_name","assignee__user__username").annotate(total=Count("id"),done=Count("id",filter=Q(state__in=["done","converted"])),overdue=Count("id",filter=~Q(state__in=FINAL)&Q(due_at__lt=timezone.now()))).order_by("-total","assignee_id")
    return page(request,rows,lambda a:{"id":a["assignee_id"],"name":a["assignee__user__display_name"] or a["assignee__user__username"] or "Non affecté","total":a["total"],"done":a["done"],"overdue":a["overdue"]})
