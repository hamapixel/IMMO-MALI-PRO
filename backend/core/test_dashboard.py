from datetime import timedelta
import pytest
from django.utils import timezone
from rentals.test_rentals import setup, session, op, void, User, PASSWORD
from organizations.models import Membership, Role, Permission
from properties.models import Property, Unit

pytestmark=pytest.mark.django_db

def url(org):
    return f"/api/v1/dashboard/{org.pk}/"

def test_dashboard_rents_and_reversal(setup):
    user,org,other,outside,lease=setup
    c=session(user)
    due=lease.rent_dues.get()
    due.due_on=timezone.localdate()-timedelta(days=1)
    due.save(update_fields=["due_on"])
    result=c.get(url(org))
    assert result.status_code==200
    data=result.json()
    assert data["property"]["occupied"]==1
    assert data["rent"]["active_tenants"]==1
    assert data["rent"]["late"]==35000
    assert data["rent"]["late_tenants"]==1
    payment=op(c,org,lease,"rent",17500,due_id=due.pk)
    assert payment.status_code==201
    data=c.get(url(org)).json()
    assert data["rent"]["received"]==17500
    assert len(data["rent"]["trend"])==6
    assert data["rent"]["trend"][-1]["amount"]==17500
    assert data["rent"]["late"]==17500
    assert void(c,org,payment.json()["id"]).status_code==200
    data=c.get(url(org)).json()
    assert data["rent"]["received"]==0
    assert data["rent"]["late"]==35000
    assert data["cash"]["balance"]==0

def test_dashboard_scope_and_units(setup):
    user,org,other,outside,lease=setup
    p=Property.objects.create(organization=org,branch=org.branches.get(),name="Immeuble",kind="building",city="Bamako",region="Bamako",container=True)
    Unit.objects.create(property=p,name="A",kind="apartment",status="available")
    Unit.objects.create(property=p,name="B",kind="apartment",status="maintenance")
    data=session(user).get(url(org)).json()
    assert data["property"]=={"total":3,"available":1,"occupied":1,"maintenance":1,"other":0}
    assert session(other).get(url(org)).status_code==404
    assert session(user,False).get(url(org)).status_code==403
    employee=User.objects.create_user(username="dashboard19",password=PASSWORD)
    member=Membership.objects.create(organization=org,user=employee)
    role=Role.objects.create(organization=org,name="Patrimoine uniquement")
    role.permissions.add(Permission.objects.get(pk="property.view"))
    member.roles.add(role)
    p.members.add(member)
    response=session(employee).get(url(org))
    assert response.status_code==200
    data=response.json()
    assert data["property"]["total"]==2
    assert data["rent"] is None and data["cash"] is None and data["sales"] is None


def test_dashboard_counts_late_tenant_once_with_multiple_dues(setup):
    user,org,other,outside,lease=setup
    from rentals.models import RentDue
    due=lease.rent_dues.get()
    today=timezone.localdate()
    due.due_on=today-timedelta(days=1)
    due.save(update_fields=["due_on"])
    previous=due.period.replace(day=1)-timedelta(days=1)
    RentDue.objects.create(lease=lease,period=previous.replace(day=1),due_on=today-timedelta(days=30),amount=35000)
    c=session(user)
    data=c.get(url(org)).json()
    assert data["rent"]["late"]==70000
    assert data["rent"]["late_tenants"]==1
    assert op(c,org,lease,"rent",17500,due_id=due.pk).status_code==201
    data=c.get(url(org)).json()
    assert data["rent"]["late"]==52500
    assert data["rent"]["late_tenants"]==1
