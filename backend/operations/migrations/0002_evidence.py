from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion
class Migration(migrations.Migration):
    dependencies=[("operations","0001_initial"),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name="Evidence",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("work",models.ForeignKey(to="operations.workitem",on_delete=django.db.models.deletion.PROTECT,related_name="evidence")),
            ("label",models.CharField(max_length=100)),
            ("data",models.BinaryField(editable=False)),
            ("mime",models.CharField(max_length=20)),
            ("size",models.PositiveIntegerField()),
            ("sha256",models.CharField(max_length=64,editable=False)),
            ("actor",models.ForeignKey(to=settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,related_name="maintenance_evidence_added")),
            ("created_at",models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.AddConstraint(model_name="evidence",constraint=models.UniqueConstraint(fields=["work","sha256"],name="ops_evidence_unique")),
    ]
