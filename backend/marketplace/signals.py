from django.db.models.signals import post_save
from django.dispatch import receiver
from django.db.models import Q
from django.contrib.auth import get_user_model
from properties.models import Property,Unit,Branch
from land.models import Parcel
from organizations.models import Organization
from platformops.models import Dossier,Subscription,Plan
from .models import Listing
from .services import withdraw_ineligible

@receiver(post_save,sender=Property)
def property_changed(sender,instance,**kwargs):
    withdraw_ineligible(Listing.objects.filter(property=instance))
@receiver(post_save,sender=Unit)
def unit_changed(sender,instance,**kwargs):
    withdraw_ineligible(Listing.objects.filter(unit=instance))
@receiver(post_save,sender=Parcel)
def parcel_changed(sender,instance,**kwargs):
    withdraw_ineligible(Listing.objects.filter(parcel=instance))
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
