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
