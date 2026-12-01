from django.db import migrations
def forwards(apps,schema_editor):
    apps.get_model("organizations","Permission").objects.using(schema_editor.connection.alias).update_or_create(code="task.manage",defaults={"label":"Gérer les tâches"})
class Migration(migrations.Migration):
    dependencies=[("organizations","0004_sales_permissions")]
    operations=[migrations.RunPython(forwards,migrations.RunPython.noop)]
