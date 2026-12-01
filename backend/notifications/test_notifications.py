import uuid
from datetime import timedelta
import pytest
from django.utils import timezone
from rentals.test_rentals import setup, session, User, PASSWORD, op
from clientportal.models import AccessGrant
from .models import Notification
from .services import owner_notice

pytestmark=pytest.mark.django_db
ROOT="/api/v1/notifications/"

def test_owner_notification_deduplication_and_read(setup):
    owner,org,other,_,_=setup
    owner_notice(org,"test:owner","subscription","Abonnement","Votre formule est disponible.")
    owner_notice(org,"test:owner","subscription","Abonnement","Votre formule est disponible.")
    assert Notification.objects.count()==1
    c=session(owner)
    data=c.get(ROOT).json()
    assert data["unread"]==1 and data["count"]==1
    pk=data["items"][0]["id"]
    assert session(other).get(ROOT).json()["count"]==0
    assert session(other).post(ROOT+f"{pk}/read/",{},format="json").status_code==404
    assert c.post(ROOT+f"{pk}/read/",{},format="json").json()["unread"]==0
    assert c.get(ROOT+"?unread=1").json()["count"]==0
    assert c.post(ROOT+"read-all/",{},format="json").status_code==200

def test_rent_notice_is_private_and_revocable(setup):
    owner,org,other,_,lease=setup
    user=User.objects.create_user(username="notice18",password=PASSWORD)
    now=timezone.now()
    grant=AccessGrant.objects.create(client=lease.tenant,user=user,token_digest="b"*64,state="active",expires_at=now+timedelta(days=1),issued_by=owner,claimed_at=now,approved_at=now)
    due=lease.rent_dues.get()
    result=op(session(owner),org,lease,"rent",10000,due_id=due.pk)
    assert result.status_code==201
    c=session(user)
    data=c.get(ROOT).json()
    assert data["count"]==1 and data["unread"]==1
    item=data["items"][0]
    assert item["category"]=="payment" and "10 000 FCFA" in item["message"]
    assert item["document"].startswith(f"/api/v1/client-portal/{grant.pk}/")
    assert session(other).get(ROOT).json()["count"]==0
    grant.state="revoked";grant.revoked_at=now;grant.save()
    assert c.get(ROOT).json()["count"]==0
    assert c.post(ROOT+f"{item['id']}/read/",{},format="json").status_code==404


def test_scheduled_rent_reminders_are_deduplicated(setup):
    from .tasks import remind_organization
    owner,org,other,_,lease=setup
    user=User.objects.create_user(username="reminder18",password=PASSWORD)
    now=timezone.now()
    grant=AccessGrant.objects.create(client=lease.tenant,user=user,token_digest="c"*64,state="active",expires_at=now+timedelta(days=1),issued_by=owner,claimed_at=now,approved_at=now)
    due=lease.rent_dues.get()
    today=timezone.localdate()
    due.due_on=today+timedelta(days=7);due.save(update_fields=["due_on"])
    remind_organization(org.pk,today)
    remind_organization(org.pk,today)
    notices=Notification.objects.filter(recipient=user,event_key__startswith="rent-reminder:")
    assert notices.count()==1
    assert "35 000 FCFA" in notices.first().message
    assert "au bureau" in notices.first().message
    assert op(session(owner),org,lease,"rent",35000,due_id=due.pk).status_code==201
    remind_organization(org.pk,today+timedelta(days=4))
    assert notices.count()==1
    grant.state="revoked";grant.revoked_at=now;grant.save()
    assert session(user).get(ROOT).json()["count"]==0

def test_subscription_reminder_is_deduplicated(setup):
    from .tasks import remind_organization
    from platformops.models import Plan,Subscription
    owner,org,_,_,_=setup
    today=timezone.localdate()
    plan=Plan.objects.create(name="Reminder plan",monthly_xof=10000)
    Subscription.objects.update_or_create(organization=org,defaults={"plan":plan,"starts_on":today-timedelta(days=20),"ends_on":today+timedelta(days=7)})
    remind_organization(org.pk,today)
    remind_organization(org.pk,today)
    qs=Notification.objects.filter(recipient=owner,event_key__startswith="subscription-reminder:")
    assert qs.count()==1
    remind_organization(org.pk,today+timedelta(days=4))
    assert qs.count()==2
