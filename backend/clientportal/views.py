import hashlib
import secrets
from datetime import timedelta,date
from django.db import transaction,IntegrityError
from django.db.models import Q,Sum,Value,BigIntegerField
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound,PermissionDenied,ValidationError
from rest_framework.response import Response
from accounts.security import rate_allowed
from organizations.models import Organization
from organizations.services import audit
from properties.views import checked,page,parse
from platformops.entitlements import allowed_permissions
from clients.models import Client,Mandate,Ownership
from clients.views import name
from leases.models import Lease
from leases.views import render_contract
from rentals.models import RentDue,Operation as RentOperation
from rentals.services import totals as rent_totals
from payouts.models import Share,Payout,Charge
from payouts.services import owner_balance
from payouts.exports import html_response,payout_receipt
from land.models import Parcel,Reservation
from sales.models import Sale,Operation as SaleOperation
from sales.services import totals as sale_totals,schedule
from sales.exports import contract_report,receipt_report
from operations.models import WorkItem
from .models import AccessGrant,MaintenanceRequest,LinkRequest

ROLES={"tenant":"tenant.view","landlord":"property.landlord.view","buyer":"land.view","seller":"land.view"}
LABELS={"tenant":"Locataire","landlord":"Bailleur","buyer":"Acheteur","seller":"Vendeur"}
LEASE_STATES=("active","ended")
FINAL=("done","cancelled")

class GrantAction(serializers.Serializer):
    action=serializers.ChoiceField(choices=["issue","approve","revoke"])
    grant_id=serializers.IntegerField(min_value=1,required=False)
    confirmed=serializers.BooleanField()
    reason=serializers.CharField(max_length=500,allow_blank=True,default="")

class ClaimInput(serializers.Serializer):
    token=serializers.RegexField(r"^[A-Za-z0-9_-]{43}$",trim_whitespace=True)

class RequestInput(serializers.Serializer):
    request_key=serializers.UUIDField()
    lease_id=serializers.IntegerField(min_value=1)
    title=serializers.CharField(max_length=150)
    description=serializers.CharField(max_length=3000)

def digest(s): return hashlib.sha256(s.encode()).hexdigest()
def roles(c):
    perms=allowed_permissions(c.organization)
    return [r for r,p in ROLES.items() if p in perms and getattr(c,"is_"+r) and (r!="landlord" or c.organization.kind=="agency")]

def admin_data(g):
    if not g: return {"state":"none"}
    result={"id":g.pk,"state":g.state,"expires_at":g.expires_at,"expired":g.state=="issued" and g.expires_at<=timezone.now()}
    if g.user_id:
        result["account"]={"id":g.user_id,"name":g.user.display_name or g.user.get_full_name() or "Compte","phone":g.user.phone or "","email":g.user.email,"active":g.user.is_active}
    return result

@never_cache
@api_view(["GET","POST"])
@transaction.atomic
def manage(request,org_id,client_id):
    org,_=checked(request,org_id,owner=True,lock=request.method=="POST")
    c=Client.objects.filter(pk=client_id,organization=org).first()
    if not c: raise NotFound()
    live=c.portal_grants.filter(state__in=["issued","pending","active"]).select_related("user").first()
    if request.method=="GET": return Response(admin_data(live))
    d=parse(GrantAction,request)
    if not d["confirmed"]: raise ValidationError("Confirmation explicite requise.")
    action=d["action"]
    if action=="issue":
        if not c.active or not roles(c): raise ValidationError("Fiche inactive ou module non disponible.")
        if live:
            if live.state in ("pending","active") or live.expires_at>timezone.now(): raise ValidationError("Révoquez d’abord l’accès ou le code existant.")
            live.state="revoked";live.revoked_at=timezone.now();live.save(update_fields=["state","revoked_at"])
        token=secrets.token_urlsafe(32)
        g=AccessGrant.objects.create(client=c,token_digest=digest(token),expires_at=timezone.now()+timedelta(days=7),issued_by=request.user)
        audit(org,request.user,"portal.issued",c.pk,{"grant":g.pk})
        return Response({**admin_data(g),"token":token},status=201)
    if not live or live.pk!=d.get("grant_id"): raise ValidationError("L’accès a changé. Actualisez la fiche.")
    if action=="approve":
        if live.state!="pending" or not c.active or not roles(c) or not live.user.is_active: raise ValidationError("Demande non valide ou expirée.")
        if live.user.is_superuser or live.user.is_staff: raise ValidationError("Compte non éligible.")
        live.state="active";live.approved_at=timezone.now();live.save(update_fields=["state","approved_at"])
        audit(org,request.user,"portal.approved",c.pk,{"grant":live.pk,"user_id":live.user_id})
        from notifications.services import emit
        emit(org,live.user_id,f"portal:{live.pk}:approved","account","Accès client approuvé","Votre agence a validé votre accès.",live)
    else:
        if not d["reason"]: raise ValidationError("Motif obligatoire.")
        live.state="revoked";live.revoked_at=timezone.now();live.save(update_fields=["state","revoked_at"])
        audit(org,request.user,"portal.revoked",c.pk,{"grant":live.pk,"reason":d["reason"]})
    return Response(admin_data(live))

@never_cache
@api_view(["POST"])
def claim(request):
    if request.user.is_superuser or request.user.is_staff: raise PermissionDenied()
    if not rate_allowed(request,"portal-claim",str(request.user.pk),limit=8,window=600): return Response({"detail":"Trop de tentatives. Réessayez plus tard."},status=429)
    d=parse(ClaimInput,request)
    key=digest(d["token"])
    # Do not disclose identity or client information from a code.
    with transaction.atomic():
        g=AccessGrant.objects.filter(token_digest=key,state="issued",expires_at__gt=timezone.now(),client__active=True,client__organization__active=True).select_related("client__organization").first()
        if not g: raise ValidationError("Code invalide ou expiré.")
        org=Organization.objects.select_for_update().get(pk=g.client.organization_id)
        g=AccessGrant.objects.filter(pk=g.pk,state="issued",expires_at__gt=timezone.now(),client__active=True,client__organization__active=True).select_related("client__organization").first()
        if not g or not roles(g.client): raise ValidationError("Code invalide ou expiré.")
        g.user=request.user;g.state="pending";g.claimed_at=timezone.now();g.save(update_fields=["user","state","claimed_at"])
        audit(org,request.user,"portal.claimed",g.client_id,{"grant":g.pk})
        from notifications.services import owner_notice
        owner_notice(org,f"portal-claim:{g.pk}","account","Liaison client à vérifier","Une demande par code est en attente. Consultez la fiche du client et son accès espace client.")
    return Response({"state":"pending"})

def grants(request):
    return AccessGrant.objects.filter(user=request.user,client__active=True,client__organization__active=True).select_related("client__organization")

@never_cache
@api_view(["GET"])
def links(request):
    if request.user.is_superuser or request.user.is_staff: raise PermissionDenied()
    qs=grants(request).filter(Q(state="active")|Q(state="pending")).order_by("client__organization__name","pk")
    def serialize(g):
        active=g.state=="active"
        return {"id":g.pk,"state":g.state,"organization":g.client.organization.name if active else "Organisation à vérifier","client":name(g.client) if active else "Demande en attente","reference":str(g.client.reference) if active else "", "roles":roles(g.client) if active else []}
    return page(request,qs,serialize)

def get_grant(request,grant_id,role):
    if role not in ROLES or request.user.is_superuser or request.user.is_staff: raise NotFound()
    g=grants(request).filter(pk=grant_id,state="active").first()
    if not g: raise NotFound()
    if role not in roles(g.client): raise NotFound()
    return g

def lock_grant(request,grant_id,role):
    g=get_grant(request,grant_id,role)
    Organization.objects.select_for_update().get(pk=g.client.organization_id)
    return get_grant(request,grant_id,role)

def lease_q(c):
    return Lease.objects.filter(organization=c.organization,tenant=c,status__in=LEASE_STATES)
def sale_q(c,role):
    return Sale.objects.filter(organization=c.organization,**{role:c})
def reservations_q(c): return Reservation.objects.filter(parcel__organization=c.organization,buyer=c)
def owner_branches(c):
    from properties.models import Branch
    return Branch.objects.filter(organization=c.organization).filter(Q(owner_shares__landlord=c)|Q(owner_payouts__landlord=c)|Q(cash_manual_operations__owner_charge__landlord=c)).distinct()
def sums(q,field): return q.aggregate(n=Sum(field))["n"] or 0
def amount(n): return f"{n:,}".replace(","," ")+" FCFA"
def date_text(d): return d.strftime("%d/%m/%Y") if d else "—"
def lease_name(l):
    s=l.snapshot or {}
    return s.get("property",l.property.name)+(" · "+(s.get("unit") or l.unit.name) if l.unit_id else "")
def due_q(c):
    return RentDue.objects.filter(lease__in=lease_q(c)).annotate(paid_total=Coalesce(Sum("operations__amount",filter=Q(operations__voided_at__isnull=True)),Value(0),output_field=BigIntegerField()))
def receipt_q(c): return RentOperation.objects.filter(lease__in=lease_q(c))
def card(o,title,subtitle="",fields=None,document=None):
    return {"id":o.pk,"title":title,"subtitle":subtitle,"fields":fields or [],"document":document}
def metric(label,value): return {"label":label,"value":value}
def docs_path(g,role,kind,pk): return f"{g.pk}/{role}/documents/{kind}/{pk}/"

@never_cache
@api_view(["GET"])
@transaction.atomic
def overview(request,grant_id,role):
    g=lock_grant(request,grant_id,role);c=g.client;perms=allowed_permissions(c.organization)
    out={"role":role,"role_label":LABELS[role],"client":name(c),"organization":c.organization.name,"headline":"Mes dossiers","value":str(0),"hint":"", "metrics":[],"recent":[],"maintenance":"maintenance.manage" in perms and role=="tenant","finance":"cash.view" in perms}
    if role=="tenant":
        dues=due_q(c);unpaid=dues.filter(paid_total__lt=models_f("amount"))
        next_due=unpaid.filter(due_on__gte=timezone.localdate()).order_by("due_on","pk").first()
        rest=sum(d.amount-d.paid_total for d in unpaid)
        late=sum(d.amount-d.paid_total for d in unpaid.filter(due_on__lt=timezone.localdate()))
        out.update(headline="Prochain loyer" if next_due else "Reste à payer",value=amount(next_due.amount-next_due.paid_total if next_due else rest),hint="Échéance : "+date_text(next_due.due_on) if next_due else "Échéances enregistrées par votre agence",metrics=[metric("Loyers à régler",amount(rest)),metric("Retards",amount(late)),metric("Baux actifs",str(lease_q(c).filter(status="active").count()))])
        out["recent"]=[rent_receipt_card(g,o) for o in receipt_q(c).filter(voided_at__isnull=True,kind="rent").select_related("due","lease__property","lease__unit").order_by("-created_at","-pk")[:3]]
    elif role=="landlord":
        out.update(headline="Mes biens",value=str(c.ownerships.filter(property__organization=c.organization).count()),hint="Biens rattachés à votre dossier")
        if "cash.view" in perms:
            totals={k:0 for k in ("gross","commission","charges","paid","balance")}
            for b in owner_branches(c):
                for k,v in owner_balance(b,c).items():
                    if k in totals: totals[k]+=v
            out.update(headline="Solde bailleur",value=amount(totals["balance"]),hint="Solde net des loyers et reversements enregistrés",metrics=[metric("Loyers encaissés",amount(totals["gross"])),metric("Commissions",amount(totals["commission"])),metric("Dépenses imputées",amount(totals["charges"])),metric("Reversé",amount(totals["paid"]))])
    else:
        ss=sale_q(c,role).exclude(state="cancelled")
        t={k:0 for k in ("paid","remaining","commission","remitted","seller_remaining")}
        for s in ss:
            for k,v in sale_totals(s).items():
                if k in t: t[k]+=v
        if role=="buyer":
            out.update(headline="Reste à régler",value=amount(t["remaining"]),hint="Acquisitions non annulées",metrics=[metric("Réglé",amount(t["paid"])),metric("Réservations actives",str(reservations_q(c).filter(state="active").count())),metric("Acquisitions",str(ss.count()))])
        else:
            out.update(headline="Solde vendeur",value=amount(t["seller_remaining"]),hint="Montants acquis, non encore reversés",metrics=[metric("Encaissements",amount(t["paid"])),metric("Commissions",amount(t["commission"])),metric("Reversé",amount(t["remitted"]))])
    return Response(out)

def models_f(field):
    from django.db.models import F
    return F(field)
def rent_receipt_card(g,o):
    return card(o,o.get_kind_display()+(" — "+o.due.period.strftime("%m/%Y") if o.due_id else ""), "Corrigé" if o.voided_at else "Enregistré",[metric("Montant",amount(o.amount)),metric("Date",date_text(timezone.localtime(o.created_at))),metric("Mode",o.get_method_display())],docs_path(g,"tenant","rent",o.pk))
def lease_card(g,l):
    t=rent_totals(l)
    return card(l,lease_name(l),l.get_status_display(),[metric("Référence",str(l.reference)),metric("Loyer mensuel",amount(l.rent_xof)),metric("Début",date_text(l.starts_on)),metric("Fin",date_text(l.ends_on)),metric("Caution détenue",amount(t["deposit_balance"])),metric("Avance disponible",amount(t["advance_balance"]))],docs_path(g,"tenant","lease",l.pk))
def sale_card(g,s,role):
    t=sale_totals(s)
    fields=[metric("Prix contractuel",amount(s.price_xof)),metric("Réglé",amount(t["paid"])),metric("Reste",amount(t["remaining"] if s.state!="cancelled" else 0))]
    if role=="seller": fields.extend([metric("Commission",amount(t["commission"])),metric("Reversé",amount(t["remitted"])),metric("Solde vendeur",amount(t["seller_remaining"]))])
    return card(s,s.snapshot.get("asset","Bien"),s.get_state_display(),fields,docs_path(g,role,"sale",s.pk))
def sale_op_card(g,o,role):
    return card(o,o.get_kind_display()+" · "+o.sale.snapshot.get("asset","Bien"),"Corrigé" if o.voided_at else "Enregistré",[metric("Montant",amount(o.amount)),metric("Date",date_text(timezone.localtime(o.created_at))),metric("Mode",o.get_method_display())],docs_path(g,role,"sale-operation",o.pk))

@never_cache
@api_view(["GET"])
@transaction.atomic
def records(request,grant_id,role,section):
    g=lock_grant(request,grant_id,role);c=g.client;perms=allowed_permissions(c.organization)
    if role=="tenant":
        if section in ("leases","contracts"): return page(request,lease_q(c).select_related("property","unit").order_by("-starts_on","pk"),lambda l:lease_card(g,l))
        if section=="dues":
            qs=due_q(c).select_related("lease__property","lease__unit").order_by("-due_on","-pk")
            return page(request,qs,lambda d:card(d,lease_name(d.lease)+" · "+d.period.strftime("%m/%Y"),"Réglée" if d.paid_total>=d.amount else "En retard" if d.due_on<timezone.localdate() else "À régler",[metric("Échéance",date_text(d.due_on)),metric("Loyer",amount(d.amount)),metric("Réglé",amount(d.paid_total)),metric("Reste",amount(d.amount-d.paid_total))]))
        if section=="receipts": return page(request,receipt_q(c).select_related("due","lease").order_by("-created_at","-pk"),lambda o:rent_receipt_card(g,o))
        if section=="maintenance" and "maintenance.manage" in perms:
            qs=MaintenanceRequest.objects.filter(grant=g,lease__tenant=c,lease__organization=c.organization).select_related("work","lease__property","lease__unit")
            return page(request,qs.order_by("-created_at","-pk"),lambda r:card(r,r.title,{"open":"Signalée","in_progress":"En intervention","resolved":"À contrôler","done":"Clôturée","cancelled":"Annulée"}[r.work.state],[metric("Logement",lease_name(r.lease)),metric("Signalement",r.description),metric("Date",date_text(timezone.localtime(r.created_at)))]))
    if role=="landlord":
        if section=="properties":
            qs=Ownership.objects.filter(client=c,property__organization=c.organization).select_related("property")
            return page(request,qs.order_by("property__name","pk"),lambda o:card(o,o.property.name,o.property.get_status_display(),[metric("Ville",o.property.city),metric("Quartier",o.property.district or "—")]))
        if section=="mandates":
            qs=Mandate.objects.filter(organization=c.organization,ownership__client=c,status__in=["active","ended"]).select_related("ownership__property")
            return page(request,qs.order_by("-starts_on","pk"),lambda m:card(m,m.ownership.property.name,m.get_status_display(),[metric("Début",date_text(m.starts_on)),metric("Fin",date_text(m.ends_on)),metric("Commission",str(m.commission_value)+(" %" if m.commission_kind=="percent" else " FCFA/mois")),metric("Conditions",m.terms or "—")],docs_path(g,role,"mandate",m.pk)))
        if "cash.view" in perms:
            if section=="statements":
                qs=owner_branches(c)
                return page(request,qs.order_by("name","pk"),lambda b:card(b,b.name,"Relevé bailleur",[metric("Solde",amount(owner_balance(b,c)["balance"]))],docs_path(g,role,"statement",b.pk)))
            if section=="income":
                qs=Share.objects.filter(landlord=c,branch__organization=c.organization).select_related("operation__lease__property")
                return page(request,qs.order_by("-event_at","-pk"),lambda s:card(s,s.operation.lease.property.name,"Correction" if s.leg==2 else "Loyer encaissé",[metric("Date",date_text(timezone.localtime(s.event_at))),metric("Brut",amount(s.gross)),metric("Commission",amount(s.commission)),metric("Net",amount(s.gross-s.commission))]))
            if section=="payouts":
                qs=Payout.objects.filter(landlord=c,branch__organization=c.organization,state__in=["paid","void"])
                return page(request,qs.order_by("-paid_at","-pk"),lambda p:card(p,"Reversement",p.get_state_display(),[metric("Montant",amount(p.amount)),metric("Date",date_text(timezone.localtime(p.paid_at)) if p.paid_at else "—"),metric("Mode",p.get_method_display())],docs_path(g,role,"payout",p.pk)))
            if section=="charges":
                qs=Charge.objects.filter(landlord=c,expense__branch__organization=c.organization).select_related("expense")
                return page(request,qs.order_by("-event_at","-pk"),lambda x:card(x,"Dépense imputée","Corrigée" if x.voided_at else "Validée",[metric("Montant",amount(x.expense.amount)),metric("Date",date_text(timezone.localtime(x.event_at))),metric("Catégorie",x.expense.get_category_display())]))
    if role in ("buyer","seller"):
        if section=="sales": return page(request,sale_q(c,role).order_by("-created_at","-pk"),lambda s:sale_card(g,s,role))
        if section=="payments":
            qs=SaleOperation.objects.filter(sale__in=sale_q(c,role),kind="payment" if role=="buyer" else "remit").select_related("sale")
            return page(request,qs.order_by("-created_at","-pk"),lambda o:sale_op_card(g,o,role))
        if role=="buyer" and section=="reservations":
            qs=reservations_q(c).select_related("parcel")
            return page(request,qs.order_by("-created_at","-pk"),lambda r:card(r,r.snapshot.get("parcel",r.parcel.name),r.get_state_display(),[metric("Référence",str(r.reference)),metric("Prix réservé",amount(r.price_xof)),metric("Date limite",date_text(r.expires_on))],docs_path(g,role,"reservation",r.pk)))
        if role=="seller" and section=="parcels":
            qs=Parcel.objects.filter(organization=c.organization,seller=c)
            return page(request,qs.order_by("code","pk"),lambda p:card(p,p.code+" · "+p.name,p.get_status_display(),[metric("Prix",amount(p.price_xof)),metric("Surface",str(p.area_m2)+" m²"),metric("Ville",p.city)]))
    raise NotFound()

def find(qs,pk):
    o=qs.filter(pk=pk).first()
    if not o: raise NotFound()
    return o

@never_cache
@api_view(["GET"])
@transaction.atomic
def documents(request,grant_id,role,kind,pk):
    g=lock_grant(request,grant_id,role);c=g.client;org=c.organization
    if role=="tenant" and kind=="lease":
        return render_contract(request,org,find(lease_q(c),pk))
    if role=="tenant" and kind=="rent":
        o=find(receipt_q(c).select_related("lease__property","lease__unit","due"),pk)
        rows=[["Référence",str(o.reference)],["Locataire",name(c)],["Bien",lease_name(o.lease)],["Nature",o.get_kind_display()],["Date",date_text(timezone.localtime(o.created_at))],["Période",date_text(o.due.period) if o.due_id else "—"],["Montant",amount(o.amount)],["Mode",o.get_method_display()],["Référence externe",o.external_reference or "—"]]
        r=html_response(org.name+" — Justificatif client","ANNULÉ — correction enregistrée" if o.voided_at else "Opération enregistrée",["Information","Valeur"],rows,"Justificatif issu du registre des encaissements.","portrait")
    elif role=="landlord" and kind=="statement" and "cash.view" in allowed_permissions(org):
        b=find(owner_branches(c),pk);t=owner_balance(b,c)
        r=html_response(org.name+" — Relevé bailleur",b.name,["Information","Valeur"],[["Bailleur",name(c)],["Loyers nets de corrections",amount(t["gross"])],["Commissions",amount(t["commission"])],["Dépenses imputées",amount(t["charges"])],["Reversements",amount(t["paid"])],["Solde",amount(t["balance"])]],"Situation à la date de consultation.","portrait")
    elif role=="landlord" and kind=="mandate":
        m=find(Mandate.objects.filter(organization=org,ownership__client=c,status__in=["active","ended"]),pk)
        r=html_response(org.name+" — Mandat de gestion",m.get_status_display(),["Information","Valeur"],[["Référence",str(m.reference)],["Bailleur",name(c)],["Bien",m.ownership.property.name],["Début",date_text(m.starts_on)],["Fin",date_text(m.ends_on)],["Commission",str(m.commission_value)+" "+("%" if m.commission_kind=="percent" else "FCFA/mois")],["Conditions",m.terms]],"Copie des conditions enregistrées.","portrait")
    elif role=="landlord" and kind=="payout" and "cash.view" in allowed_permissions(org):
        p=find(Payout.objects.filter(landlord=c,branch__organization=org,state__in=["paid","void"]),pk)
        r=html_response(org.name+" — Reversement bailleur",p.get_state_display(),["Information","Valeur"],[["Référence",str(p.reference)],["Bailleur",name(c)],["Montant",amount(p.amount)],["Mode",p.get_method_display()],["Date",date_text(timezone.localtime(p.paid_at)) if p.paid_at else "—"]],"Opération déclarée effectuée ; aucune preuve bancaire indépendante.","portrait")
    elif role=="buyer" and kind=="reservation":
        o=find(reservations_q(c),pk)
        r=html_response(org.name+" — Réservation",o.get_state_display(),["Information","Valeur"],[["Référence",str(o.reference)],["Acheteur",name(c)],["Parcelle",o.snapshot.get("parcel",o.parcel.name)],["Prix réservé",amount(o.price_xof)],["Date limite",date_text(o.expires_on)]],"Réservation interne non financière. Ne constitue pas un titre de propriété.","portrait")
    elif role in ("buyer","seller") and kind=="sale":
        s=find(sale_q(c,role),pk);t=sale_totals(s)
        r=contract_report(s,{"reference":str(s.reference),"asset":s.snapshot["asset"],"asset_reference":s.snapshot["asset_reference"],"buyer":s.snapshot["buyer"],"seller":s.snapshot["seller"],"commission_expected":t["commission_expected"],"installments":schedule(s,t["paid"])})
    elif role in ("buyer","seller") and kind=="sale-operation":
        o=find(SaleOperation.objects.filter(sale__in=sale_q(c,role),kind="payment" if role=="buyer" else "remit"),pk)
        r=html_response(org.name+" — Justificatif de vente","ANNULÉ" if o.voided_at else "Opération enregistrée",["Information","Valeur"],[["Référence",str(o.reference)],["Bien",o.sale.snapshot["asset"]],["Client",name(c)],["Nature",o.get_kind_display()],["Montant",amount(o.amount)],["Mode",o.get_method_display()],["Date",date_text(timezone.localtime(o.created_at))]],"Ce document ne constitue pas un titre de propriété.","portrait")
    else: raise NotFound()
    audit(org,request.user,"portal.document",g.client_id,{"kind":kind,"object":pk})
    return r

@never_cache
@api_view(["GET"])
@transaction.atomic
def installments(request,grant_id,role,sale_id):
    if role not in ("buyer","seller"): raise NotFound()
    g=lock_grant(request,grant_id,role);s=find(sale_q(g.client,role),sale_id)
    return Response({"asset":s.snapshot["asset"],"state":s.state,"items":schedule(s,sale_totals(s)["paid"])})

@never_cache
@api_view(["GET","POST"])
@transaction.atomic
def maintenance(request,grant_id):
    g=lock_grant(request,grant_id,"tenant");c=g.client;org=c.organization
    if "maintenance.manage" not in allowed_permissions(org): raise PermissionDenied()
    qs=lease_q(c).filter(status="active",property__branch__active=True).select_related("property","unit").exclude(property__status="sold").exclude(unit__status="sold")
    if request.method=="GET":
        return page(request,qs.order_by("-starts_on","pk"),lambda l:{"id":l.pk,"label":lease_name(l)})
    d=parse(RequestInput,request)
    old=MaintenanceRequest.objects.filter(grant=g,request_key=d["request_key"]).first()
    if old:
        if old.lease_id!=d["lease_id"] or old.title!=d["title"] or old.description!=d["description"]: raise ValidationError("Référence déjà utilisée.")
        return Response({"id":old.pk,"state":old.work.state})
    if not rate_allowed(request,"portal-maintenance",str(request.user.pk),limit=12,window=3600): return Response({"detail":"Trop de signalements."},status=429)
    l=find(qs,d["lease_id"])
    if MaintenanceRequest.objects.filter(lease=l,work__state__in=["open","in_progress","resolved"]).count()>=10: raise ValidationError("Trop de demandes ouvertes pour ce bail.")
    try:
        with transaction.atomic():
            w=WorkItem.objects.create(organization=org,branch=l.property.branch,property=l.property,unit=l.unit,kind="maintenance",title=("Signalement locataire — "+d["title"])[:150],description=d["description"],actor=request.user,request_key=d["request_key"])
            r=MaintenanceRequest.objects.create(grant=g,lease=l,work=w,request_key=d["request_key"],title=d["title"],description=d["description"])
    except IntegrityError: raise ValidationError("Référence déjà utilisée.")
    audit(org,request.user,"portal.maintenance_requested",w.pk,{"lease":l.pk,"client":c.pk})
    from notifications.services import owner_notice
    owner_notice(org,f"maintenance:{w.pk}:requested","maintenance","Nouveau signalement","Un locataire a transmis une demande de maintenance.")
    return Response({"id":r.pk,"state":w.state},status=201)


class DirectRequestInput(serializers.Serializer):
    agency_code=serializers.UUIDField()
    message=serializers.CharField(max_length=500,allow_blank=True,default="")


class ReviewInput(serializers.Serializer):
    action=serializers.ChoiceField(choices=["approve","reject"])
    client_id=serializers.IntegerField(min_value=1,required=False)
    confirmed=serializers.BooleanField()


def request_row(item, director=False):
    state=item.state
    if state=="approved" and item.grant.state!="active":
        state="revoked"
    data={"id":item.pk,"organization":item.organization.name,"state":state,"message":item.message,"created_at":item.created_at}
    if director:
        u=item.user
        data["account"]={"name":u.display_name or u.get_full_name() or "Compte","phone":u.phone or "","email":u.email,"active":u.is_active}
    return data


@never_cache
@api_view(["GET","POST"])
@transaction.atomic
def direct_requests(request):
    u=request.user
    if u.is_staff or u.is_superuser or u.account_type!="client":
        raise PermissionDenied()
    if request.method=="GET":
        qs=LinkRequest.objects.filter(user=u).select_related("organization","grant").order_by("-created_at","-pk")
        return page(request,qs,request_row)
    if not rate_allowed(request,"portal-direct",str(u.pk),limit=8,window=3600):
        return Response({"detail":"Trop de tentatives. Réessayez plus tard."},status=429)
    d=parse(DirectRequestInput,request)
    org=Organization.objects.select_for_update().filter(pk=d["agency_code"],active=True,founder__is_active=True).first()
    if not org or "tenant.view" not in allowed_permissions(org):
        raise ValidationError("Code agence invalide ou agence indisponible.")
    item=LinkRequest.objects.filter(organization=org,user=u,state="pending").first()
    if item:
        return Response(request_row(item))
    if AccessGrant.objects.filter(client__organization=org,client__active=True,client__is_tenant=True,user=u,state="active").exists():
        raise ValidationError("Vous disposez déjà d’un accès locataire auprès de cette agence.")
    if LinkRequest.objects.filter(organization=org,state="pending").count()>=200:
        raise ValidationError("Trop de demandes en attente. Contactez votre agence.")
    item=LinkRequest.objects.create(organization=org,user=u,message=d["message"])
    audit(org,u,"portal.requested",item.pk,{})
    from notifications.services import owner_notice
    owner_notice(org,f"portal-request:{item.pk}","account","Nouvelle demande d’accès locataire","Un client souhaite accéder à son dossier. Ouvrez Locataires → Demandes d’accès pour vérifier son identité.")
    return Response(request_row(item),status=201)


@never_cache
@api_view(["GET","POST"])
@transaction.atomic
def review_requests(request,org_id,request_id=None):
    org,_=checked(request,org_id,owner=True,lock=request.method=="POST")
    if request.method=="GET":
        if request_id is not None: raise NotFound()
        qs=LinkRequest.objects.filter(organization=org,state="pending").select_related("organization","user","grant").order_by("created_at","pk")
        return page(request,qs,lambda x:request_row(x,True))
    item=LinkRequest.objects.filter(pk=request_id,organization=org,state="pending").select_related("user","organization").first()
    if not item: raise NotFound()
    d=parse(ReviewInput,request)
    if not d["confirmed"]: raise ValidationError("Confirmation explicite requise.")
    now=timezone.now()
    if d["action"]=="approve":
        u=item.user
        if not u.is_active or u.is_staff or u.is_superuser or u.account_type!="client":
            raise ValidationError("Compte non éligible.")
        c=Client.objects.filter(pk=d.get("client_id"),organization=org,is_tenant=True,active=True).first()
        if not c or "tenant" not in roles(c):
            raise ValidationError("Sélectionnez une fiche locataire active de votre organisation.")
        g=c.portal_grants.filter(state__in=["issued","pending","active"]).first()
        if g and g.state in ("pending","active") and g.user_id!=u.pk:
            raise ValidationError("Cette fiche est déjà liée ou en attente de vérification pour un autre compte. Vérifiez la fiche avant toute révocation.")
        if g and g.state=="issued":
            g.state="revoked";g.revoked_at=now;g.save(update_fields=["state","revoked_at"])
            g=None
        if g is None:
            g=AccessGrant.objects.create(client=c,user=u,token_digest=digest(secrets.token_urlsafe(32)),state="active",expires_at=now,issued_by=request.user,claimed_at=now,approved_at=now)
        elif g.state=="pending":
            g.state="active";g.approved_at=now;g.save(update_fields=["state","approved_at"])
        item.state="approved";item.grant=g
        audit(org,request.user,"portal.approved",c.pk,{"grant":g.pk,"user_id":u.pk,"request":item.pk})
        from notifications.services import emit
        emit(org,u.pk,f"portal:{g.pk}:approved","account","Accès client approuvé","Votre agence a validé votre accès.",g)
    else:
        item.state="rejected"
        audit(org,request.user,"portal.request_rejected",item.pk,{})
    item.reviewed_at=now
    item.save(update_fields=["state","grant","reviewed_at"])
    return Response(request_row(item,True))
