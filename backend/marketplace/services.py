from django.db.models import Q,F
from .models import Listing

def eligible(qs=None):
    if qs is None: qs=Listing.objects.all()
    parent=Q(property__organization_id=F("organization_id"),property__branch_id=F("branch_id"))
    house=parent&Q(parcel__isnull=True,unit__isnull=True,property__container=False,property__status="available")
    unit=parent&Q(parcel__isnull=True,unit__property_id=F("property_id"),property__container=True,property__status__in=["available","occupied"],unit__status="available")
    parcel=Q(property__isnull=True,unit__isnull=True,parcel__organization_id=F("organization_id"),parcel__branch_id=F("branch_id"),parcel__status="available",offer="sale",price_xof=F("parcel__price_xof"))
    house &= (Q(offer="rent",price_xof=F("property__rent_xof"))|Q(offer="sale",price_xof=F("property__sale_xof")))
    unit &= (Q(offer="rent",price_xof=F("unit__rent_xof"))|Q(offer="sale",price_xof=F("unit__sale_xof")))
    unassigned=Q(organization__platform_subscription__isnull=True)
    modules=Q(organization__platform_subscription__plan__modules__contains=["listings"])
    built=unassigned|Q(organization__platform_subscription__plan__modules__contains=["property","listings"])
    land=unassigned|Q(organization__platform_subscription__plan__modules__contains=["land","listings"])
    return qs.filter(organization__active=True,organization__founder__is_active=True,branch__active=True,branch__organization_id=F("organization_id"),organization__verification__status="approved").filter(unassigned|modules).filter(((house|unit)&built)|(parcel&land))

def public_queryset():
    return eligible(Listing.objects.filter(state="published",photos__isnull=False)).distinct()

def withdraw_ineligible(qs):
    candidates=qs.filter(state__in=["published","pending"])
    candidates.exclude(pk__in=eligible(candidates).values("pk")).update(state="withdrawn",reason="Disponibilité, prix ou autorisation modifiés. Nouvelle validation requise.")
