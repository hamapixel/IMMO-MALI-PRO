from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[("notifications","0001_initial"),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name="PushDevice",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("user",models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,to=settings.AUTH_USER_MODEL)),
            ("endpoint",models.URLField(max_length=1000,unique=True)),
            ("p256dh",models.CharField(max_length=100)),
            ("auth",models.CharField(max_length=40)),
            ("session_digest",models.CharField(max_length=64)),
            ("expires_at",models.DateTimeField()),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.CreateModel(name="PushDelivery",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("device",models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,to="notifications.pushdevice")),
            ("notification",models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,to="notifications.notification")),
            ("state",models.CharField(max_length=12,default="attempted",choices=[("attempted","Tentative"),("sent","Envoyée"),("failed","Échec")])),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ],options={"constraints":[models.UniqueConstraint(fields=["device","notification"],name="push_device_notice_once")]}),
    ]
