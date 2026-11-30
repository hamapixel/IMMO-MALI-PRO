import uuid
from django.conf import settings
import django.db.models.deletion
from django.db import migrations, models

class Migration(migrations.Migration):
    initial=True
    dependencies=[("rentals","0001_initial"),("properties","0001_initial"),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name="CashDay",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("branch",models.ForeignKey(to="properties.branch",on_delete=django.db.models.deletion.PROTECT,related_name="cash_days")),
            ("day",models.DateField()),
            ("opening_count",models.PositiveBigIntegerField()),
            ("opening_expected",models.BigIntegerField()),
            ("opening_reason",models.CharField(max_length=500, blank=True)),
            ("opened_by",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="cash_days_opened")),
            ("opened_at",models.DateTimeField(auto_now_add=True)),
            ("closing_count",models.PositiveBigIntegerField(null=True, blank=True)),
            ("closing_expected",models.BigIntegerField(null=True, blank=True)),
            ("closing_reason",models.CharField(max_length=500, blank=True)),
            ("closed_by",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="cash_days_closed", null=True, blank=True)),
            ("closed_at",models.DateTimeField(null=True, blank=True)),
        ]),
        migrations.AddConstraint(model_name="cashday",constraint=models.UniqueConstraint(fields=["branch","day"],name="cash_one_day_branch")),
        migrations.AddConstraint(model_name="cashday",constraint=models.CheckConstraint(condition=(models.Q(closed_at__isnull=True,closed_by__isnull=True,closing_count__isnull=True,closing_expected__isnull=True)|models.Q(closed_at__isnull=False,closed_by__isnull=False,closing_count__isnull=False,closing_expected__isnull=False)),name="cash_day_close_consistent")),

        migrations.CreateModel(name="ManualOperation",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("branch",models.ForeignKey(to="properties.branch",on_delete=django.db.models.deletion.PROTECT,related_name="cash_manual_operations")),
            ("reference",models.UUIDField(default=uuid.uuid4, unique=True, editable=False)),
            ("request_key",models.UUIDField(unique=True, editable=False)),
            ("kind",models.CharField(max_length=12, choices=[("income","Recette diverse"),("expense","Dépense"),("transfer","Transfert"),("opening","Fonds initial")])),
            ("method",models.CharField(max_length=8, choices=[("cash","Espèces"),("om","Orange Money"),("moov","Moov Money"),("bank","Banque")])),
            ("destination",models.CharField(max_length=8, choices=[("cash","Espèces"),("om","Orange Money"),("moov","Moov Money"),("bank","Banque")], blank=True)),
            ("amount",models.PositiveBigIntegerField()),
            ("category",models.CharField(max_length=24, choices=[("other_income","Recettes diverses"),("maintenance","Entretien / travaux"),("utilities","Eau / électricité"),("transport","Transport"),("office","Fournitures"),("salary","Personnel"),("tax","Taxes / frais"),("other_expense","Autres dépenses"),("transfer","Transfert interne"),("opening","Fonds initial")])),
            ("note",models.CharField(max_length=500)),
            ("external_reference",models.CharField(max_length=100, blank=True)),
            ("state",models.CharField(max_length=10, choices=[("pending","En attente"),("posted","Validée"),("void","Annulée"),("rejected","Refusée")], default="pending")),
            ("actor",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="cash_manual_created")),
            ("created_at",models.DateTimeField(auto_now_add=True)),
            ("decided_by",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="cash_manual_decided", null=True, blank=True)),
            ("decided_at",models.DateTimeField(null=True, blank=True)),
            ("decision_reason",models.CharField(max_length=500, blank=True)),
        ]),
        migrations.AddConstraint(model_name="manualoperation",constraint=models.CheckConstraint(condition=models.Q(amount__gt=0),name="cash_manual_positive")),
        migrations.AddConstraint(model_name="manualoperation",constraint=models.UniqueConstraint(fields=["branch","method"],condition=models.Q(kind="opening"),name="cash_one_baseline_account")),

        migrations.CreateModel(name="Entry",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("branch",models.ForeignKey(to="properties.branch",on_delete=django.db.models.deletion.PROTECT,related_name="cash_entries")),
            ("method",models.CharField(max_length=8, choices=[("cash","Espèces"),("om","Orange Money"),("moov","Moov Money"),("bank","Banque")])),
            ("amount",models.BigIntegerField()),
            ("category",models.CharField(max_length=24)),
            ("label",models.CharField(max_length=250)),
            ("event_at",models.DateTimeField()),
            ("actor",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="cash_entries")),
            ("rental",models.ForeignKey(to="rentals.operation",on_delete=django.db.models.deletion.PROTECT,related_name="cash_entries", null=True, blank=True)),
            ("manual",models.ForeignKey(to="cashbook.manualoperation",on_delete=django.db.models.deletion.PROTECT,related_name="entries", null=True, blank=True)),
            ("leg",models.PositiveSmallIntegerField(default=1)),
        ]),
        migrations.AddConstraint(model_name="entry",constraint=models.CheckConstraint(condition=~models.Q(amount=0),name="cash_entry_nonzero")),
        migrations.AddConstraint(model_name="entry",constraint=models.CheckConstraint(condition=(models.Q(rental__isnull=False,manual__isnull=True)|models.Q(rental__isnull=True,manual__isnull=False)),name="cash_entry_one_source")),
        migrations.AddConstraint(model_name="entry",constraint=models.UniqueConstraint(fields=["rental","leg"],name="cash_rental_leg_unique")),
        migrations.AddConstraint(model_name="entry",constraint=models.UniqueConstraint(fields=["manual","leg"],name="cash_manual_leg_unique")),
        migrations.AddIndex(model_name="entry",index=models.Index(fields=["branch","event_at"],name="cash_branch_date_idx")),
    ]
