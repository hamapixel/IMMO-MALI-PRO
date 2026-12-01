from django.db.models.signals import pre_save,post_save
from django.dispatch import receiver
from django.contrib.auth import get_user_model
from properties.models import Property,Unit,Branch
from land.models import Parcel
from organizations.models import Organization
from platformops.models import Dossier,Subscription,Plan
from .models import Listing
from .services import withdraw_ineligible

# Public descriptive fields must be re-moderated if the asset changes.
@receiver(pre_save,sender=Property)
@receiver(pre_save,sender=Unit)
@receiver(pre_save,sender=Parcel)
def capture_public_changes(sender,instance,raw=False,**kwargs):
    instance._listing_public_changed=False
    if raw or not instance.pk: return
    fields=["kind","area_m2"] if sender==Unit else ["region","city","district","area_m2"]+([] if sender==Parcel else ["kind","container"])
    old=sender.objects.filter(pk=instance.pk).values(*fields).first()
    if old: instance._listing_public_changed=any(old[f]!=getattr(instance,f) for f in fields)

def update_asset(qs,instance):
    if getattr(instance,"_listing_public_changed",False):
        qs.filter(state__in=["published","pending"]).update(state="withdrawn",reason="Informations publiques du bien modifiées. Nouvelle validation requise.")
    withdraw_ineligible(qs)

@receiver(post_save,sender=Property)
def property_changed(sender,instance,**kwargs):
    update_asset(Listing.objects.filter(property=instance),instance)
@receiver(post_save,sender=Unit)
def unit_changed(sender,instance,**kwargs):
    update_asset(Listing.objects.filter(unit=instance),instance)
@receiver(post_save,sender=Parcel)
def parcel_changed(sender,instance,**kwargs):
    update_asset(Listing.objects.filter(parcel=instance),instance)
@receiver(post_save,sender=Branch)
def branch_changed(sender,instance,**kwargs):
    withdraw_ineligible(Listing.objects.filter(branch=instance))
@receiver(post_save,sender=Organization)
def org_changed(sender,instance,**kwargs):
    withdraw_ineligible(Listing.objects.filter(organization=instance))
@receiver(post_save,sender=Dossier)
@receiver(post_save,sender=Subscription)
def authorization_changed(sender,instance,**kwargs):
    withdraw_ineligible(Listing.objects.filter(organization_id=instance.organization_id))
@receiver(post_save,sender=Plan)
def plan_changed(sender,instance,**kwargs):
    withdraw_ineligible(Listing.objects.filter(organization__platform_subscription__plan=instance))
@receiver(post_save,sender=get_user_model())
def founder_changed(sender,instance,**kwargs):
    if not instance.is_active:
        withdraw_ineligible(Listing.objects.filter(organization__founder=instance))
