from django.db import migrations, models
import django.db.models.deletion
class Migration(migrations.Migration):
    dependencies=[("payments","0001_initial")]
    operations=[migrations.CreateModel(name="SandboxCheckout",fields=[
        ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
        ("intent",models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,related_name="sandbox_checkout",to="payments.paymentintent")),
        ("token",models.CharField(max_length=160,unique=True,null=True,blank=True)),
        ("checkout_url",models.URLField(max_length=300,blank=True)),
        ("state",models.CharField(max_length=16,default="creating",choices=[("creating","Création"),("unknown","À rapprocher"),("pending","En attente"),("completed","Test réussi"),("cancelled","Annulé"),("failed","Échec")])),
        ("created_at",models.DateTimeField(auto_now_add=True)),
        ("checked_at",models.DateTimeField(null=True,blank=True)),
    ],options={"constraints":[models.CheckConstraint(condition=models.Q(state__in=["creating","unknown","pending","completed","cancelled","failed"]),name="sandbox_checkout_states")]})]
