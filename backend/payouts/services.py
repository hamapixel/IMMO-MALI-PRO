from decimal import Decimal, ROUND_HALF_UP
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

def rounded_fee(gross,kind,value,due_amount):
    gross=Decimal(gross)
    raw=gross*value/100 if kind=="percent" else gross*min(value,Decimal(due_amount))/Decimal(due_amount)
    return int(min(gross,raw).quantize(Decimal("1"),rounding=ROUND_HALF_UP))

def total(qs,field):
    return qs.aggregate(n=Sum(field))["n"] or 0

def record_share(o,Share,Entry,AuditLog,reverse=False,db="default"):
    """Called under the organization lock; historical migration passes frozen model classes."""
    if o.kind not in ("rent","apply") or o.lease.organization.kind!="agency": return
    shares=Share.objects.using(db)
    leg=2 if reverse else 1
    if shares.filter(operation_id=o.pk,leg=leg).exists(): return
    original=shares.filter(operation_id=o.pk,leg=1).first() if reverse else None
    if reverse and not original: raise ValidationError("Répartition d’origine introuvable.")
    qs=shares.filter(operation__due_id=o.due_id)
    policy=original or qs.filter(leg=1).order_by("event_at","pk").first()
    if policy:
        attrs={k:getattr(policy,k) for k in ("branch_id","landlord_id","mandate_id","commission_kind","commission_value","review_reason")}
    else:
        l=o.lease;m=l.mandate
        branch=Entry.objects.using(db).filter(rental_id=o.pk,leg=1).values_list("branch_id",flat=True).first() or l.property.branch_id
        attrs=dict(branch_id=branch,landlord_id=None,mandate_id=l.mandate_id,commission_kind="",commission_value=0,review_reason="")
        reason=""
        if not m or m.organization_id!=l.organization_id or m.ownership.property_id!=l.property_id or m.ownership.client.organization_id!=l.organization_id:
            reason="Mandat rattaché absent ou incohérent."
        elif m.status not in ("active","ended") or o.due.due_on<m.starts_on or m.ends_on and o.due.due_on>m.ends_on:
            reason="Échéance hors période du mandat."
        elif m.status=="ended":
            ended=AuditLog.objects.using(db).filter(organization_id=l.organization_id,action="mandate.ended",target=str(m.pk)).order_by("-created_at").first()
            if not ended or o.due.due_on>timezone.localdate(ended.created_at): reason="Fin du mandat à vérifier."
        if reason: attrs["review_reason"]=reason
        else: attrs.update(landlord_id=m.ownership.client_id,commission_kind=m.commission_kind,commission_value=m.commission_value)
    gross=-o.amount if reverse else o.amount
    prior=total(qs,"gross");prior_fee=total(qs,"commission")
    if prior+gross<0: raise ValidationError("Répartition de loyer incohérente.")
    fee=rounded_fee(prior+gross,attrs["commission_kind"],Decimal(attrs["commission_value"]),o.due.amount)-prior_fee if attrs["landlord_id"] else 0
    shares.create(operation_id=o.pk,leg=leg,gross=gross,commission=fee,event_at=o.voided_at if reverse else o.created_at,**attrs)

def post_share(o):
    from .models import Share
    from cashbook.models import Entry
    from organizations.models import AuditLog
    record_share(o,Share,Entry,AuditLog)

def reverse_share(o):
    from .models import Share
    from cashbook.models import Entry
    from organizations.models import AuditLog
    record_share(o,Share,Entry,AuditLog,True)

def owner_balance(branch,landlord):
    from .models import Share,Payout,Charge
    qs=Share.objects.filter(branch=branch,landlord=landlord)
    gross=total(qs,"gross");fee=total(qs,"commission")
    charges=total(Charge.objects.filter(expense__branch=branch,landlord=landlord,voided_at__isnull=True),"expense__amount")
    paid=total(Payout.objects.filter(branch=branch,landlord=landlord,state="paid"),"amount")
    pending=total(Payout.objects.filter(branch=branch,landlord=landlord,state="pending"),"amount")
    net=gross-fee-charges-paid
    return dict(gross=gross,commission=fee,charges=charges,paid=paid,pending=pending,balance=net,available=max(0,net-pending))

def post_payout(p,actor,reverse=False):
    from cashbook.models import Entry,CashDay
    from cashbook.services import balance
    if p.method=="cash" and not CashDay.objects.filter(branch=p.branch,day=timezone.localdate(),closed_at__isnull=True).exists():
        raise ValidationError("Ouvrez la caisse espèces de cette agence avant le reversement ou sa correction.")
    if not reverse and balance(p.branch,p.method)<p.amount: raise ValidationError("Solde du compte financier insuffisant.")
    Entry.objects.create(branch=p.branch,method=p.method,amount=p.amount if reverse else -p.amount,category="owner_payout",label="Reversement bailleur",event_at=p.decided_at,actor=actor,payout=p,leg=2 if reverse else 1)

def reverse_charge(expense,actor,reason):
    from .models import Charge
    charge=Charge.objects.filter(expense=expense,voided_at__isnull=True).first()
    if charge:
        charge.voided_at=timezone.now();charge.voided_by=actor;charge.void_reason=reason
        charge.save(update_fields=["voided_at","voided_by","void_reason"])
