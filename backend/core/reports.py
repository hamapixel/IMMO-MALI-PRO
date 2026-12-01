"""Read-only reporting over existing business records."""
from collections import Counter, defaultdict
from django.db import transaction
from .report_pdf import pdf_response
from django.db.models import Q, Sum
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from organizations.services import audit, permission_codes
from properties.views import checked, visible
from properties.models import Unit
from cashbook import views as cash
from cashbook.models import Entry, METHODS
from cashbook.exports import excel_table
from payouts.exports import html_response
from rentals import views as rents
from rentals.models import RentDue
from sales import views as sales

TITLES = {"finance": "Rapport financier", "property": "Rapport immobilier",
          "rent": "Rapport des loyers", "sales": "Rapport des ventes"}
REQUIRED = {"finance": {"cash.view"}, "property": {"property.view"},
            "rent": {"tenant.view"}, "sales": {"land.view", "cash.view"}}
LIMIT = 10000

def bounded(qs):
    if qs.count() > LIMIT:
        raise ValidationError("Réduisez les filtres : 10 000 lignes maximum.")
    return qs

def metric(label, value, money=True):
    return {"label": label, "value": value, "money": money}

def make_report(request, org, member, kind, a, b):
    q = request.query_params.get("q", "").strip()[:100]
    if kind == "finance":
        bs = cash.selected(request, org, member)
        all_entries = Entry.objects.filter(branch__in=bs)
        qs = bounded(cash.filtered(request, bs)).select_related("branch").order_by("-event_at", "-pk")
        headers = ["Date", "Agence", "Compte", "Nature", "Montant signé (FCFA)"]
        rows = [[timezone.localtime(e.event_at).strftime("%d/%m/%Y %H:%M"), e.branch.name,
                 dict(METHODS).get(e.method, e.method), e.label, e.amount] for e in qs]
        buckets = defaultdict(lambda: [0, 0])
        daily = (b-a).days <= 62
        for e in qs:
            if e.category in ('transfer','opening'):
                continue
            key = timezone.localtime(e.event_at).strftime('%Y-%m-%d' if daily else '%Y-%m')
            buckets[key][0 if e.amount > 0 else 1] += abs(e.amount)
        chart = {'title':'Évolution des flux de trésorerie','money':True,'groups':[{'label':k,'values': [{'label':'Entrées','value':v[0]},{'label':'Sorties','value':v[1]}]} for k,v in sorted(buckets.items())]}
        s = cash.stats(qs)
        metrics = [metric("Entrées hors transferts et fonds initiaux", s["inflows"]),
                   metric("Sorties hors transferts et fonds initiaux", s["outflows"]),
                   metric("Variation nette filtrée", s["net"]),
                   metric("Solde fin de période (agences sélectionnées)", cash.total(all_entries.filter(event_at__date__lte=b)))]
        note = "Flux de trésorerie, pas bénéfice comptable. Les corrections sont des écritures signées. Le solde inclut les fonds initiaux et ignore la recherche."
    elif kind == "property":
        qs = visible(org, member)
        raw = request.query_params.get("branch", "")
        if raw:
            qs = qs.filter(branch_id=cash.branch_for(org, member, raw).pk)
        if q:
            qs = qs.filter(Q(name__icontains=q)|Q(city__icontains=q)|Q(district__icontains=q))
        props = bounded(qs).select_related("branch").order_by("name", "pk")
        units = bounded(Unit.objects.filter(property__in=qs, property__container=True)).select_related("property__branch").order_by("property__name", "name", "pk")
        if qs.count() + units.count() > LIMIT:
            raise ValidationError("Réduisez les filtres : 10 000 lignes maximum.")
        headers = ["Agence", "Bien / logement", "Type", "Statut actuel", "Loyer (FCFA)", "Prix de vente (FCFA)"]
        assets = [(p, p.branch.name, p.name) for p in props if not p.container]
        assets += [(u, u.property.branch.name, u.property.name+" / "+u.name) for u in units]
        rows = [[branch, name, x.get_kind_display(), x.get_status_display(), x.rent_xof, x.sale_xof] for x, branch, name in assets]
        metrics = [metric("Biens et logements autonomes", len(assets), False)] + [
            metric(label, sum(x.status == state for x, _, _ in assets), False)
            for state, label in [("occupied", "Occupés"), ("available", "Disponibles"), ("maintenance", "En travaux")]]
        counts = Counter(x.get_status_display() for x, _, _ in assets)
        chart = {'title':'Répartition du patrimoine','money':False,'groups':[{'label':'Statuts actuels','values':[{'label':k,'value':v} for k,v in sorted(counts.items())]}]}
        note = "État actuel du patrimoine, sans reconstitution historique. Les immeubles contenant des logements ne sont pas comptés deux fois. Les dates ne s’appliquent pas."
    elif kind == "rent":
        leases = rents.search_leases(request, rents.scoped(org, member))
        raw = request.query_params.get("branch", "")
        if raw:
            leases = leases.filter(property__branch_id=cash.branch_for(org, member, raw).pk)
        qs = bounded(rents.with_paid(RentDue.objects.filter(lease__in=leases, due_on__range=(a,b)))).select_related("lease__property", "lease__tenant", "lease__unit").order_by("-due_on", "-pk")
        headers = ["Échéance", "Bien", "Locataire", "Attendu (FCFA)", "Réglé (FCFA)", "Restant (FCFA)"]
        rows = [[d.due_on.strftime("%d/%m/%Y"), rents.lease_info(d.lease)["property"],
                 rents.lease_info(d.lease)["tenant"], d.amount, d.paid_total, d.amount-d.paid_total] for d in qs]
        metrics = [metric("Loyers attendus", sum(r[3] for r in rows)),
                   metric("Échéances réglées", sum(r[4] for r in rows)),
                   metric("Restant à régler", sum(r[5] for r in rows)),
                   metric("En retard", sum(d.amount-d.paid_total for d in qs if d.due_on<timezone.localdate()))]
        chart = {'title':'Règlement des échéances','money':True,'groups':[{'label':'Loyers','values':[{'label':'Réglés','value':sum(r[4] for r in rows)},{'label':'Restants','value':sum(r[5] for r in rows)}]}]}
        note = "Situation actuelle des échéances de la période, incluant les imputations d’avance et excluant les opérations annulées. Ce n’est pas un flux de caisse historique."
    else:
        qs = bounded(sales.filtered(request, org, member).filter(created_at__date__range=(a,b))).select_related("branch").prefetch_related("operations", "installments").order_by("-created_at", "-pk")
        records = [sales.sale_data(s) for s in qs]
        headers = ["Bien", "Agence", "Statut", "Prix (FCFA)", "Réglé (FCFA)", "Restant (FCFA)"]
        rows = [[r["asset"], r["branch"], {"active":"Sous contrat","completed":"Clôturée","cancelled":"Annulée"}[r["state"]],
                 r["price_xof"], r["paid"], r["remaining"] if r["state"]!="cancelled" else 0] for r in records]
        active = [r for r in records if r["state"]!="cancelled"]
        metrics = [metric("Contrats non annulés", len(active), False),
                   metric("Prix contractuel", sum(r["price_xof"] for r in active)),
                   metric("Réglé à ce jour", sum(r["paid"] for r in active)),
                   metric("Restant à régler", sum(r["remaining"] for r in active))]
        chart = {'title':'Règlement des ventes non annulées','money':True,'groups':[{'label':'Ventes','values':[{'label':'Réglé','value':sum(r['paid'] for r in active)},{'label':'Restant','value':sum(r['remaining'] for r in active)}]}]}
        note = "Contrats créés pendant la période, règlements cumulés à ce jour. Les contrats annulés figurent dans le registre mais sont exclus des indicateurs."
    totals = metrics
    return headers, rows, metrics, note, chart, totals

@never_cache
@api_view(["GET"])
@transaction.atomic
def report(request, org_id, kind):
    if kind not in TITLES:
        raise ValidationError("Rapport inconnu.")
    org, member = checked(request, org_id, "report.financial", lock=True)
    codes = permission_codes(member)
    if not REQUIRED[kind].issubset(codes):
        raise PermissionDenied("Accès à ce rapport non autorisé.")
    if kind == "rent" and not codes.intersection(rents.READ):
        raise PermissionDenied("Accès aux échéances non autorisé.")
    a,b = cash.daterange(request)
    mode = request.query_params.get("export", "")
    paper = request.query_params.get("paper", "landscape")
    if mode not in ("", "xlsx", "print", "pdf") or paper not in ("portrait", "landscape"):
        raise ValidationError("Format invalide.")
    raw = request.query_params.get("branch", "")
    if raw:
        try:
            branch_id = int(raw)
            if not 0 < branch_id < 2**63:
                raise ValueError()
        except ValueError:
            raise ValidationError("Agence invalide.")
        cash.branch_for(org, member, branch_id)
    headers, rows, metrics, note, chart, totals = make_report(request, org, member, kind, a, b)
    title = org.name + " — " + TITLES[kind]
    period = "État actuel" if kind == "property" else f"Du {a:%d/%m/%Y} au {b:%d/%m/%Y}"
    if mode:
        audit(org, request.user, "report.exported", org.pk, {"kind":kind,"format":mode,"start":str(a),"end":str(b)})
        summary = " · ".join(f'{m["label"]} : {m["value"]}'+(" FCFA" if m["money"] else "") for m in metrics)
        if mode == "pdf":
            return pdf_response(title, period, headers, rows, totals, note, paper, f"rapport-{kind}.pdf")
        footer = [[m["label"],m["value"]] + [""]*(len(headers)-2) for m in totals]
        if mode == "xlsx":
            return excel_table([[title],[period],[note],headers]+rows+[["Totaux de la sélection"]]+footer, f"rapport-{kind}.xlsx")
        return html_response(title, period, headers, rows, note+" · Totaux : "+summary, paper)
    try:
        number = max(1, int(request.query_params.get("page", "1")))
    except ValueError:
        raise ValidationError("Page invalide.")
    pages = max(1, (len(rows)+11)//12)
    number = min(number, pages)
    return Response({"title":TITLES[kind],"period":period,"headers":headers,"rows":rows[(number-1)*12:number*12],
                     "metrics":metrics,"chart":chart,"totals":totals,"note":note,"count":len(rows),"page":number,"pages":pages,
                     "branches":[{"id":x.pk,"name":x.name} for x in cash.branches(org,member).order_by("name")]})
