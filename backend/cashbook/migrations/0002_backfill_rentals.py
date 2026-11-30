from django.db import migrations

def forwards(apps,schema_editor):
    Operation=apps.get_model("rentals","Operation")
    Entry=apps.get_model("cashbook","Entry")
    db=schema_editor.connection.alias
    signs={"rent":1,"deposit":1,"advance":1,"refund_deposit":-1,"refund_advance":-1}
    batch=[]
    for o in Operation.objects.using(db).filter(kind__in=signs).select_related("lease__property").iterator(chunk_size=500):
        if o.method not in ("cash","om","moov","bank"): continue
        values=dict(branch_id=o.lease.property.branch_id,method=o.method,category=o.kind,label=o.get_kind_display(),rental_id=o.pk)
        batch.append(Entry(**values,amount=signs[o.kind]*o.amount,event_at=o.created_at,actor_id=o.actor_id,leg=1))
        if o.voided_at:
            batch.append(Entry(**values,amount=-signs[o.kind]*o.amount,event_at=o.voided_at,actor_id=o.voided_by_id,leg=2))
        if len(batch)>=500:
            Entry.objects.using(db).bulk_create(batch,ignore_conflicts=True);batch=[]
    Entry.objects.using(db).bulk_create(batch,ignore_conflicts=True)

class Migration(migrations.Migration):
    dependencies=[("cashbook","0001_initial")]
    operations=[migrations.RunPython(forwards,migrations.RunPython.noop)]
