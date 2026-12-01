import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial=True
    dependencies=[("clients","0002_sales_roles"),("properties","0002_sales_states"),("organizations","0004_sales_permissions"),("cashbook","0004_sale_source"),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name="Provider",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("organization",models.ForeignKey(to="organizations.organization",on_delete=django.db.models.deletion.PROTECT,related_name="providers")),
            ("name",models.CharField(max_length=150)),
            ("trade",models.CharField(max_length=100)),
            ("phone",models.CharField(max_length=24,blank=True)),
            ("active",models.BooleanField(default=True)),
        ]),
        migrations.AddConstraint(model_name="provider",constraint=models.UniqueConstraint(fields=["organization","name","trade"],name="ops_provider_unique")),
        migrations.CreateModel(name="WorkItem",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("organization",models.ForeignKey(to="organizations.organization",on_delete=django.db.models.deletion.PROTECT,related_name="work_items")),
            ("branch",models.ForeignKey(to="properties.branch",on_delete=django.db.models.deletion.PROTECT,related_name="work_items")),
            ("property",models.ForeignKey(to="properties.property",on_delete=django.db.models.deletion.PROTECT,related_name="work_items",null=True,blank=True)),
            ("unit",models.ForeignKey(to="properties.unit",on_delete=django.db.models.deletion.PROTECT,related_name="work_items",null=True,blank=True)),
            ("assignee",models.ForeignKey(to="organizations.membership",on_delete=django.db.models.deletion.PROTECT,related_name="work_items",null=True,blank=True)),
            ("provider",models.ForeignKey(to="operations.provider",on_delete=django.db.models.deletion.PROTECT,related_name="work_items",null=True,blank=True)),
            ("prospect",models.ForeignKey(to="operations.workitem",on_delete=django.db.models.deletion.PROTECT,related_name="visits",null=True,blank=True)),
            ("client",models.ForeignKey(to="clients.client",on_delete=django.db.models.deletion.PROTECT,related_name="converted_prospects",null=True,blank=True)),
            ("reference",models.UUIDField(default=uuid.uuid4,unique=True,editable=False)),
            ("request_key",models.UUIDField(unique=True,editable=False)),
            ("kind",models.CharField(max_length=12,choices=[("task","Tâche"),("prospect","Prospect"),("visit","Visite"),("maintenance","Intervention")])),
            ("title",models.CharField(max_length=150)),
            ("description",models.TextField(blank=True)),
            ("contact_first_name",models.CharField(max_length=100,blank=True)),
            ("contact_last_name",models.CharField(max_length=100,blank=True)),
            ("phone",models.CharField(max_length=24,blank=True)),
            ("email",models.EmailField(blank=True)),
            ("interest",models.CharField(max_length=8,choices=[("rent","Location"),("buy","Achat")],blank=True)),
            ("budget_xof",models.PositiveBigIntegerField(default=0)),
            ("estimate_xof",models.PositiveBigIntegerField(default=0)),
            ("priority",models.CharField(max_length=8,choices=[("normal","Normale"),("high","Haute"),("urgent","Urgente")],default="normal")),
            ("state",models.CharField(max_length=16,default='open')),
            ("due_at",models.DateTimeField(null=True,blank=True)),
            ("result",models.TextField(blank=True)),
            ("conversion_role",models.CharField(max_length=8,blank=True)),
            ("actor",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="work_items_created")),
            ("created_at",models.DateTimeField(auto_now_add=True)),
            ("updated_at",models.DateTimeField(auto_now=True)),
            ("closed_at",models.DateTimeField(null=True,blank=True)),
        ]),
        migrations.AddConstraint(model_name="workitem",constraint=models.CheckConstraint(condition=(models.Q(kind="task",state__in=["open","in_progress","done","cancelled"])|models.Q(kind="prospect",state__in=["open","contacted","qualified","converted","lost"])|models.Q(kind="visit",state__in=["open","done","cancelled"])|models.Q(kind="maintenance",state__in=["open","in_progress","resolved","done","cancelled"])),name="ops_kind_state")),
        migrations.AddConstraint(model_name="workitem",constraint=models.CheckConstraint(condition=(models.Q(unit__isnull=True)|models.Q(property__isnull=False)),name="ops_unit_property")),
        migrations.AddConstraint(model_name="workitem",constraint=models.CheckConstraint(condition=(models.Q(kind="prospect")|models.Q(client__isnull=True)),name="ops_client_prospect")),
        migrations.CreateModel(name="ExpenseLink",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("work",models.ForeignKey(to="operations.workitem",on_delete=django.db.models.deletion.PROTECT,related_name="expenses")),
            ("expense",models.OneToOneField(to="cashbook.manualoperation",on_delete=django.db.models.deletion.PROTECT,related_name="maintenance_link")),
            ("actor",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="maintenance_expenses_linked")),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),

    ]
