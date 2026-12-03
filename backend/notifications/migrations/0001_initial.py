from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial=True
    dependencies=[migrations.swappable_dependency(settings.AUTH_USER_MODEL),("organizations","0001_initial"),("clientportal","0001_initial")]
    operations=[migrations.CreateModel(name="Notification",fields=[
        ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
        ("recipient",models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name="notifications",to=settings.AUTH_USER_MODEL)),
        ("organization",models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,to="organizations.organization")),
        ("grant",models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,null=True,blank=True,to="clientportal.accessgrant")),
        ("category",models.CharField(max_length=20,choices=[("payment","Paiements"),("maintenance","Maintenance"),("listing","Annonces"),("subscription","Abonnements"),("account","Compte")])),
        ("event_key",models.CharField(max_length=150)),
        ("title",models.CharField(max_length=150)),
        ("message",models.CharField(max_length=500)),
        ("document_path",models.CharField(max_length=250,blank=True)),
        ("created_at",models.DateTimeField(auto_now_add=True)),
        ("read_at",models.DateTimeField(null=True,blank=True)),
    ],options={"constraints":[models.UniqueConstraint(fields=["recipient","event_key"],name="notification_recipient_event")],"indexes":[models.Index(fields=["recipient","read_at","-created_at"],name="notification_inbox_idx")]})]
