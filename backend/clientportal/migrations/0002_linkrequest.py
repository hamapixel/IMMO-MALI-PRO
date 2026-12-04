from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("clientportal","0001_initial"),("organizations","0006_organizationbrand"),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="LinkRequest", fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("organization",models.ForeignKey(to="organizations.organization",on_delete=django.db.models.deletion.PROTECT,related_name="portal_link_requests")),
            ("user",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="portal_link_requests")),
            ("message",models.CharField(max_length=500,blank=True)),
            ("state",models.CharField(max_length=10,choices=[("pending","En attente"),("approved","Acceptée"),("rejected","Refusée")],default="pending")),
            ("grant",models.ForeignKey(to="clientportal.accessgrant",on_delete=django.db.models.deletion.PROTECT,null=True,blank=True,related_name="link_requests")),
            ("created_at",models.DateTimeField(auto_now_add=True)),
            ("reviewed_at",models.DateTimeField(null=True,blank=True)),
        ]),
        migrations.AddConstraint(model_name="linkrequest",constraint=models.UniqueConstraint(fields=["organization","user"],condition=models.Q(state="pending"),name="portal_one_pending_request")),
        migrations.AddConstraint(model_name="linkrequest",constraint=models.CheckConstraint(condition=(models.Q(state="pending",grant__isnull=True,reviewed_at__isnull=True)|models.Q(state="approved",grant__isnull=False,reviewed_at__isnull=False)|models.Q(state="rejected",grant__isnull=True,reviewed_at__isnull=False)),name="portal_request_state")),
    ]
