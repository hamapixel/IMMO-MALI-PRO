from calendar import monthrange
from datetime import date
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from .models import RentDue, Operation

def month(d):
    return d.replace(day=1)

def next_month(d):
    return date(d.year+1,1,1) if d.month==12 else date(d.year,d.month+1,1)

def generate(lease,today=None):
    # Caller holds organization lock. Full monthly rent, no implicit prorating.
    today=today or timezone.localdate()
    if lease.status not in ("active","ended"): return 0
    end=min(d for d in (today,lease.ends_on,lease.closed_on) if d is not None)
    if end<lease.starts_on: return 0
    current=month(lease.starts_on)
    last=month(end)
    existing=set(lease.rent_dues.values_list("period",flat=True))
    new=[]
    while current<=last:
        if current not in existing:
            due=date(current.year,current.month,min(lease.due_day,monthrange(current.year,current.month)[1]))
            # First and final partial month: payable within actual contractual period.
            due=max(due,lease.starts_on)
            contractual_end=min((x for x in (lease.ends_on,lease.closed_on) if x is not None),default=None)
            if contractual_end: due=min(due,contractual_end)
            new.append(RentDue(lease=lease,period=current,due_on=due,amount=lease.rent_xof))
            if len(new)>=120: break
        if current==last: break
        current=next_month(current)
    RentDue.objects.bulk_create(new)
    return len(new)

def totals(lease,exclude=None):
    qs=lease.rent_operations.filter(voided_at__isnull=True)
    if exclude is not None: qs=qs.exclude(pk=exclude)
    sums={x["kind"]:x["total"] for x in qs.values("kind").annotate(total=Sum("amount"))}
    n=lambda k:sums.get(k,0)
    return {"deposit_received":n("deposit"),"deposit_balance":n("deposit")-n("refund_deposit")-n("retain_deposit"),
            "deposit_remaining":max(0,lease.deposit_xof-n("deposit")) if lease.status=="active" else 0,
            "advance_received":n("advance"),"advance_applied":n("apply"),"advance_refunded":n("refund_advance"),
            "advance_balance":n("advance")-n("apply")-n("refund_advance")}

def paid(due,exclude=None):
    qs=due.operations.filter(voided_at__isnull=True)
    if exclude is not None: qs=qs.exclude(pk=exclude)
    return qs.aggregate(total=Sum("amount"))["total"] or 0

def check_operation(lease,due,kind,amount,note):
    if lease.status not in ("active","ended"):
        raise ValidationError("Le bail doit être activé.")
    b=totals(lease)
    if kind in ("rent","apply"):
        if not due or due.lease_id!=lease.pk: raise ValidationError("Échéance invalide.")
        if amount>due.amount-paid(due): raise ValidationError("Le versement dépasse le reste à payer.")
    if kind=="deposit" and amount>max(0,lease.deposit_xof-b["deposit_received"]):
        raise ValidationError("Le versement dépasse la caution prévue.")
    if kind in ("refund_deposit","retain_deposit") and amount>b["deposit_balance"]:
        raise ValidationError("Solde de caution insuffisant.")
    if kind in ("apply","refund_advance") and amount>b["advance_balance"]:
        raise ValidationError("Solde d’avance insuffisant.")
    if kind in ("refund_deposit","retain_deposit","refund_advance") and not note.strip():
        raise ValidationError("Motif obligatoire.")
    if kind in ("refund_deposit","retain_deposit") and lease.status!="ended":
        raise ValidationError("Clôturez le bail avant de restituer ou retenir la caution.")
    if kind in ("deposit","advance") and lease.status!="active":
        raise ValidationError("Ce versement nécessite un bail actif.")

def check_void(op):
    b=totals(op.lease,exclude=op.pk)
    if min(b["deposit_balance"],b["advance_balance"])<0:
        raise ValidationError("Annulez d’abord les opérations qui utilisent ces fonds.")
    if op.due_id and paid(op.due,exclude=op.pk)>op.due.amount:
        raise ValidationError("Solde d’échéance incohérent.")
