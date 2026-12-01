from calendar import monthrange
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from cashbook.models import CashDay,Entry
from cashbook.services import balance

def commission(s,paid):
    if s.seller_id is None: return 0
    amount=Decimal(paid)*s.commission_value/(100 if s.commission_kind=="percent" else s.price_xof)
    return min(paid,int(amount.quantize(Decimal("1"),rounding=ROUND_HALF_UP)))

def totals(s):
    ops=s.operations.filter(voided_at__isnull=True)
    sums={r["kind"]:r["total"] for r in ops.values("kind").annotate(total=Sum("amount"))}
    paid=sums.get("payment",0);remitted=sums.get("remit",0)
    fee=commission(s,paid)
    seller_net=paid-fee if s.seller_id else 0
    return {"paid":paid,"remaining":s.price_xof-paid,"commission":fee,"commission_expected":commission(s,s.price_xof),"seller_net":seller_net,"remitted":remitted,"seller_remaining":seller_net-remitted}

def schedule(s,paid):
    rows=[];remaining=paid
    for i in s.installments.all().order_by("number"):
        allocated=min(i.amount,remaining);remaining-=allocated
        due=i.amount-allocated
        rows.append({"number":i.number,"due_on":i.due_on,"amount":i.amount,"paid":allocated,"remaining":due,"late":due>0 and i.due_on<timezone.localdate() and s.state=="active"})
    return rows

def add_month(d,n):
    y,m=divmod(d.year*12+d.month-1+n,12)
    return date(y,m+1,min(d.day,monthrange(y,m+1)[1]))

def payment_schedule(price,deposit,count,first_due,today):
    if not 0<=deposit<=price: raise ValidationError("Acompte invalide.")
    rest=price-deposit
    if rest==0:
        if count!=0: raise ValidationError("Aucune mensualité pour un paiement intégral prévu.")
        return [(today,price)]
    if not 1<=count<=120 or rest<count: raise ValidationError("Nombre d’échéances invalide.")
    if not today<=first_due<=add_month(today,120): raise ValidationError("Date de première échéance invalide.")
    q,r=divmod(rest,count)
    rows=[(today,deposit)] if deposit else []
    rows.extend((add_month(first_due,i),q+(1 if i<r else 0)) for i in range(count))
    return rows

def cash_guard(branch,method,amount):
    if not branch.active: raise ValidationError("Agence inactive.")
    if method=="cash" and not CashDay.objects.filter(branch=branch,day=timezone.localdate(),closed_at__isnull=True).exists():
        raise ValidationError("Ouvrez la caisse espèces avant cette opération.")
    if amount<0 and balance(branch,method)<-amount: raise ValidationError("Solde du compte insuffisant.")

def post(o):
    amount=o.amount if o.kind=="payment" else -o.amount
    cash_guard(o.sale.branch,o.method,amount)
    Entry.objects.create(branch=o.sale.branch,method=o.method,amount=amount,category="sale_payment" if o.kind=="payment" else "sale_remit",label=o.get_kind_display(),event_at=o.created_at,actor=o.actor,sale_operation=o,leg=1)

def reverse(o):
    e=o.cash_entries.filter(leg=1).first()
    if not e: raise ValidationError("Écriture d’origine introuvable.")
    cash_guard(e.branch,e.method,-e.amount)
    Entry.objects.create(branch=e.branch,method=e.method,amount=-e.amount,category=e.category,label=e.label,event_at=o.voided_at,actor=o.voided_by,sale_operation=o,leg=2)
