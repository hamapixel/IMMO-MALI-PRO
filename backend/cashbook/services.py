from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from .models import CashDay, Entry, METHODS

SIGNS={"rent":1,"deposit":1,"advance":1,"refund_deposit":-1,"refund_advance":-1}
METHOD_KEYS={x[0] for x in METHODS}

def balance(branch,method):
    return Entry.objects.filter(branch=branch,method=method).aggregate(total=Sum("amount"))["total"] or 0

def guard_cash(branch,method):
    """Caller holds the organization lock, as for all P09 mutations."""
    if method!="cash": return
    today=timezone.localdate()
    if not CashDay.objects.filter(branch=branch).exists(): return
    if not CashDay.objects.filter(branch=branch,day=today,closed_at__isnull=True).exists():
        raise ValidationError("Ouvrez la caisse espèces de cette agence pour aujourd’hui avant l’opération.")

def post_rental(o):
    if o.kind not in SIGNS: return
    branch=o.lease.property.branch
    if o.method not in METHOD_KEYS: raise ValidationError("Compte financier invalide.")
    guard_cash(branch,o.method)
    amount=SIGNS[o.kind]*o.amount
    if amount<0 and o.method=="cash" and CashDay.objects.filter(branch=branch).exists() and balance(branch,o.method)+amount<0:
        raise ValidationError("Solde espèces insuffisant.")
    Entry.objects.create(branch=branch,method=o.method,amount=amount,category=o.kind,label=o.get_kind_display(),event_at=o.created_at,actor=o.actor,rental=o,leg=1)

def reverse_rental(o):
    if o.kind not in SIGNS: return
    original=Entry.objects.filter(rental=o,leg=1).first()
    if not original: raise ValidationError("Écriture d’origine introuvable. Contactez le support.")
    guard_cash(original.branch,original.method)
    if original.amount>0 and original.method=="cash" and CashDay.objects.filter(branch=original.branch).exists() and balance(original.branch,original.method)<original.amount:
        raise ValidationError("Solde espèces insuffisant pour cette correction.")
    Entry.objects.create(branch=original.branch,method=original.method,amount=-original.amount,category=original.category,label=original.label,event_at=o.voided_at,actor=o.voided_by,rental=o,leg=2)

def post_manual(o,actor):
    now=timezone.now()
    if o.kind=="opening":
        if CashDay.objects.filter(branch=o.branch).exists():
            raise ValidationError("Les fonds initiaux doivent être saisis avant la première ouverture de caisse.")
    else:
        if (o.method=="cash" or o.kind=="transfer" and o.destination=="cash") and not CashDay.objects.filter(branch=o.branch,day=timezone.localdate(),closed_at__isnull=True).exists():
            raise ValidationError("Ouvrez la caisse espèces avant cette opération.")
        guard_cash(o.branch,o.method)
        if o.kind=="transfer": guard_cash(o.branch,o.destination)
    amount=-o.amount if o.kind in ("expense","transfer") else o.amount
    if amount<0 and balance(o.branch,o.method)<o.amount: raise ValidationError("Solde du compte insuffisant.")
    Entry.objects.create(branch=o.branch,method=o.method,amount=amount,category=o.category,label=o.get_kind_display(),event_at=now,actor=actor,manual=o,leg=1)
    if o.kind=="transfer":
        Entry.objects.create(branch=o.branch,method=o.destination,amount=o.amount,category=o.category,label=o.get_kind_display(),event_at=now,actor=actor,manual=o,leg=2)

def reverse_manual(o,actor):
    originals=list(o.entries.filter(leg__in=[1,2]).order_by("leg"))
    if not originals: raise ValidationError("Écriture d’origine introuvable.")
    for e in originals:
        guard_cash(e.branch,e.method)
        if e.amount>0 and balance(e.branch,e.method)<e.amount:
            raise ValidationError("Solde du compte insuffisant pour cette correction.")
    now=timezone.now()
    for e in originals:
        Entry.objects.create(branch=e.branch,method=e.method,amount=-e.amount,category=e.category,label=e.label,event_at=now,actor=actor,manual=o,leg=e.leg+2)
