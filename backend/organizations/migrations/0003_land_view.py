from django.db import migrations

def forwards(apps,schema_editor):
    Permission=apps.get_model("organizations","Permission")
    Permission.objects.using(schema_editor.connection.alias).update_or_create(code="land.view",defaults={"label":"Consulter le foncier"})

class Migration(migrations.Migration):
    dependencies=[("organizations","0002_seed")]
    operations=[migrations.RunPython(forwards,migrations.RunPython.noop)]
