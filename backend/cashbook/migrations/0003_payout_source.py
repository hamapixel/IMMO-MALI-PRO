from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[("cashbook","0002_backfill_rentals"),("payouts","0001_initial")]
    operations=[
        migrations.RemoveConstraint(model_name="entry",name="cash_entry_one_source"),
        migrations.AddField(model_name="entry",name="payout",field=models.ForeignKey(to="payouts.payout",on_delete=django.db.models.deletion.PROTECT,related_name="cash_entries",null=True,blank=True)),
        migrations.AddConstraint(model_name="entry",constraint=models.CheckConstraint(condition=(models.Q(rental__isnull=False,manual__isnull=True,payout__isnull=True)|models.Q(rental__isnull=True,manual__isnull=False,payout__isnull=True)|models.Q(rental__isnull=True,manual__isnull=True,payout__isnull=False)),name="cash_entry_one_source")),
        migrations.AddConstraint(model_name="entry",constraint=models.UniqueConstraint(fields=["payout","leg"],name="cash_payout_leg_unique")),
    ]
