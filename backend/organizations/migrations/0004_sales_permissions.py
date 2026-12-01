from django.db import migrations
def forwards(apps,schema_editor):
    Permission=apps.get_model("organizations","Permission")
    for code,label in {"land.collect":"Encaisser une vente","land.reverse":"Corriger un règlement de vente","land.remit":"Reverser les fonds d’une vente"}.items():
        Permission.objects.using(schema_editor.connection.alias).update_or_create(code=code,defaults={"label":label})
class Migration(migrations.Migration):
    dependencies=[("organizations","0003_land_view")]
    operations=[migrations.RunPython(forwards,migrations.RunPython.noop)]
