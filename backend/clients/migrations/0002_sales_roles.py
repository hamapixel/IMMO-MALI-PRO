from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[("clients","0001_initial")]
    operations=[
        migrations.RemoveConstraint(model_name="client",name="client_has_role"),
        migrations.AddField(model_name="client",name="is_buyer",field=models.BooleanField(default=False)),
        migrations.AddField(model_name="client",name="is_seller",field=models.BooleanField(default=False)),
        migrations.AddConstraint(model_name="client",constraint=models.CheckConstraint(condition=models.Q(is_landlord=True)|models.Q(is_tenant=True)|models.Q(is_buyer=True)|models.Q(is_seller=True),name="client_has_role")),
    ]
