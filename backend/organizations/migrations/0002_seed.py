from django.db import migrations

# Immutable snapshot of the P03 catalog.
CATALOG = {"property.view":"Consulter les biens","property.create":"Créer un bien","property.update":"Modifier un bien","tenant.view":"Consulter les locataires","tenant.manage":"Gérer les locataires","lease.create":"Préparer un bail","lease.validate":"Valider un bail","rent.collect":"Encaisser un loyer","rent.reverse":"Corriger un encaissement","receipt.print":"Imprimer un reçu","land.manage":"Gérer le foncier","land.reserve":"Réserver une parcelle","land.sell":"Valider une vente","expense.create":"Saisir une dépense","expense.approve":"Valider une dépense","payout.create":"Préparer un reversement","payout.approve":"Valider un reversement","listing.publish":"Publier une annonce","listing.unpublish":"Retirer une annonce","report.financial":"Consulter les rapports financiers","visit.manage":"Gérer les visites","prospect.manage":"Gérer les prospects","maintenance.manage":"Gérer les travaux","cash.view":"Consulter la caisse","cash.manage":"Gérer la caisse","remittance.create":"Remettre les fonds"}
PRESETS = {"Agent immobilier":["property.view","visit.manage","prospect.manage","listing.publish","listing.unpublish"],"Agent de recouvrement":["tenant.view","rent.collect","receipt.print","remittance.create"],"Comptable":["cash.view","cash.manage","expense.create","report.financial","payout.create","receipt.print"],"Employé polyvalent":[]}


def forwards(apps, schema_editor):
    Permission = apps.get_model("organizations", "Permission")
    Organization = apps.get_model("organizations", "Organization")
    Membership = apps.get_model("organizations", "Membership")
    Role = apps.get_model("organizations", "Role")
    AuditLog = apps.get_model("organizations", "AuditLog")
    User = apps.get_model("accounts", "User")
    for code, label in CATALOG.items():
        Permission.objects.update_or_create(code=code, defaults={"label": label})
    for user in User.objects.filter(account_type__in=["agency", "owner"], is_superuser=False).iterator():
        org, created = Organization.objects.get_or_create(founder_id=user.pk, defaults={"name": user.display_name or (user.first_name + " " + user.last_name).strip() or user.username, "kind": user.account_type})
        if created:
            Membership.objects.create(organization=org, user_id=user.pk)
            for name, codes in PRESETS.items():
                role = Role.objects.create(organization=org, name=name)
                role.permissions.set(Permission.objects.filter(code__in=codes))
            AuditLog.objects.create(organization=org, actor_id=user.pk, action="organization.created", target=str(org.pk))


class Migration(migrations.Migration):
    dependencies = [("organizations", "0001_initial")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
