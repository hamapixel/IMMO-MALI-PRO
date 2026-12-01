from django.db import migrations,models
class Migration(migrations.Migration):
    dependencies=[("land","0001_initial")]
    operations=[migrations.AlterField(model_name="parcel",name="status",field=models.CharField(max_length=12,choices=[("available","Disponible"),("reserved","Réservée"),("blocked","Bloquée"),("disputed","Litigieuse"),("selling","Sous contrat"),("sold","Vendue")],default="available")),migrations.AlterField(model_name="reservation",name="state",field=models.CharField(max_length=12,choices=[("active","Active"),("released","Libérée"),("expired","Expirée"),("converted","Convertie en vente")],default="active"))]
