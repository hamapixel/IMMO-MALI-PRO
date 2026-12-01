from django.db import migrations,models
class Migration(migrations.Migration):
    dependencies=[("properties","0001_initial")]
    operations=[migrations.AlterField(model_name="property",name="status",field=models.CharField(max_length=16, choices=[["available","Disponible"],["occupied","Occupé"],["maintenance","En travaux"],["inactive","Indisponible"],["sale_locked","Sous contrat de vente"],["sold","Vendu"]], default="available")),migrations.AlterField(model_name="unit",name="status",field=models.CharField(max_length=16, choices=[["available","Disponible"],["occupied","Occupé"],["maintenance","En travaux"],["inactive","Indisponible"],["sale_locked","Sous contrat de vente"],["sold","Vendu"]], default="available"))]
