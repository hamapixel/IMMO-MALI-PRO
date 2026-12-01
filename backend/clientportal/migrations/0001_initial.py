import uuid
from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion
class Migration(migrations.Migration):
    initial=True
    dependencies=[("clients","0002_sales_roles"),("leases","0001_initial"),("operations","0002_evidence"),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name="AccessGrant",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("client",models.ForeignKey(to="clients.client",on_delete=django.db.models.deletion.PROTECT,related_name="portal_grants")),
            ("user",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,null=True,blank=True,related_name="client_portal_grants")),
            ("token_digest",models.CharField(max_length=64,unique=True,editable=False)),
            ("state",models.CharField(max_length=10,choices=[("issued","Code émis"),("pending","À vérifier"),("active","Actif"),("revoked","Révoqué")],default="issued")),
            ("expires_at",models.DateTimeField()),
            ("issued_by",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="portal_grants_issued")),
            ("created_at",models.DateTimeField(auto_now_add=True)),
            ("claimed_at",models.DateTimeField(null=True,blank=True)),
            ("approved_at",models.DateTimeField(null=True,blank=True)),
            ("revoked_at",models.DateTimeField(null=True,blank=True)),
        ]),
        migrations.AddConstraint(model_name="accessgrant",constraint=models.UniqueConstraint(fields=["client"],condition=models.Q(state__in=["issued","pending","active"]),name="portal_one_live_grant")),
        migrations.AddConstraint(model_name="accessgrant",constraint=models.CheckConstraint(condition=(models.Q(state="issued",user__isnull=True,claimed_at__isnull=True,approved_at__isnull=True,revoked_at__isnull=True)|models.Q(state="pending",user__isnull=False,claimed_at__isnull=False,approved_at__isnull=True,revoked_at__isnull=True)|models.Q(state="active",user__isnull=False,claimed_at__isnull=False,approved_at__isnull=False,revoked_at__isnull=True)|models.Q(state="revoked",revoked_at__isnull=False)),name="portal_grant_state")),
        migrations.CreateModel(name="MaintenanceRequest",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("grant",models.ForeignKey(to="clientportal.accessgrant",on_delete=django.db.models.deletion.PROTECT,related_name="maintenance_requests")),
            ("lease",models.ForeignKey(to="leases.lease",on_delete=django.db.models.deletion.PROTECT,related_name="portal_requests")),
            ("work",models.OneToOneField(to="operations.workitem",on_delete=django.db.models.deletion.PROTECT,related_name="portal_request")),
            ("request_key",models.UUIDField(default=uuid.uuid4,unique=True,editable=False)),
            ("title",models.CharField(max_length=150)),
            ("description",models.TextField()),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
    ]
