from django.db import migrations

def forwards(apps,schema_editor):
    # Replay original and reversal events chronologically, including partial payments.
    from payouts.services import record_share
    Operation=apps.get_model("rentals","Operation")
    Share=apps.get_model("payouts","Share")
    Entry=apps.get_model("cashbook","Entry")
    AuditLog=apps.get_model("organizations","AuditLog")
    db=schema_editor.connection.alias
    qs=Operation.objects.using(db).filter(kind__in=["rent","apply"],lease__organization__kind="agency").select_related("lease__organization","lease__property","lease__mandate__ownership__client","due")
    from heapq import merge
    def events(rows,reverse):
        for o in rows.iterator(chunk_size=500):
            yield (o.voided_at if reverse else o.created_at,o.pk,int(reverse),o)
    for _,_,rev,o in merge(events(qs.order_by("created_at","pk"),False),events(qs.filter(voided_at__isnull=False).order_by("voided_at","pk"),True),key=lambda e:e[:3]):
        record_share(o,Share,Entry,AuditLog,bool(rev),db)

class Migration(migrations.Migration):
    dependencies=[("payouts","0001_initial"),("cashbook","0003_payout_source")]
    operations=[migrations.RunPython(forwards,migrations.RunPython.noop)]
