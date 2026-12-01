from django.db.models import Q,F,Case,When,Value,BooleanField
from .models import Listing

def requirements():
    parent=Q(property__organization_id=F("organization_id"),property__branch_id=F("branch_id"))
    house=parent&Q(parcel__isnull=True,unit__isnull=True,property__container=False,property__status="available")
    unit=parent&Q(parcel__isnull=True,unit__property_id=F("property_id"),property__container=True,property__status__in=["available","occupied"],unit__status="available")
    parcel=Q(property__isnull=True,unit__isnull=True,parcel__organization_id=F("organization_id"),parcel__branch_id=F("branch_id"),parcel__status="available",offer="sale")
    house_price=Q(unit__isnull=True,parcel__isnull=True)&(Q(offer="rent",price_xof=F("property__rent_xof"))|Q(offer="sale",price_xof=F("property__sale_xof")))
    unit_price=Q(unit__isnull=False,parcel__isnull=True)&(Q(offer="rent",price_xof=F("unit__rent_xof"))|Q(offer="sale",price_xof=F("unit__sale_xof")))
    parcel_price=Q(parcel__isnull=False,price_xof=F("parcel__price_xof"))
    unassigned=Q(organization__platform_subscription__isnull=True)
    built=unassigned|Q(organization__platform_subscription__plan__modules__contains=["property","listings"])
    land=unassigned|Q(organization__platform_subscription__plan__modules__contains=["land","listings"])
    return [
        ("organization","Organisation et succursale actives","Contactez le directeur ou le support : organisation, compte fondateur ou succursale inactive.",Q(organization__active=True,organization__founder__is_active=True,branch__active=True,branch__organization_id=F("organization_id"))),
        ("dossier","Dossier administratif vérifié","Complétez et soumettez le dossier administratif. Le superadministrateur doit le valider.",Q(organization__verification__status="approved")),
        ("asset","Bien disponible","Vérifiez le statut et le rattachement du bien dans le patrimoine ou le foncier.",house|unit|parcel),
        ("price","Prix à jour","Modifiez et enregistrez le brouillon pour reprendre le prix actuel du bien.",house_price|unit_price|parcel_price),
        ("plan","Formule autorisant les annonces","Vérifiez les modules Annonces et Patrimoine ou Foncier de votre abonnement.",(Q(parcel__isnull=True)&built)|(Q(parcel__isnull=False)&land)),
    ]

def eligible(qs=None):
    if qs is None: qs=Listing.objects.all()
    for _,_,_,condition in requirements():
        qs=qs.filter(condition)
    return qs

def publication_checks(o,has_photos=None):
    checks=requirements()
    annotations={"check_"+code:Case(When(condition,then=Value(True)),default=Value(False),output_field=BooleanField()) for code,_,_,condition in checks}
    values=Listing.objects.filter(pk=o.pk).annotate(**annotations).values(*annotations).first() or {}
    result=[{"code":code,"label":label,"ok":bool(values.get("check_"+code)),"help":help_text} for code,label,help_text,_ in checks]
    result.append({"code":"photos","label":"Au moins une photo réelle","ok":o.photos.exists() if has_photos is None else has_photos,"help":"Ajoutez au moins une photo du bien dans Gérer les photos."})
    return result

def public_queryset():
    return eligible(Listing.objects.filter(state="published",photos__isnull=False)).distinct()

def withdraw_ineligible(qs):
    candidates=qs.filter(state__in=["published","pending"])
    candidates.exclude(pk__in=eligible(candidates).values("pk")).update(state="withdrawn",reason="Disponibilité, prix ou autorisation modifiés. Nouvelle validation requise.")
