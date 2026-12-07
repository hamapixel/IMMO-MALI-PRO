from django.core.management.base import BaseCommand, CommandError
from payments import saspay


class Command(BaseCommand):
    help = "Check SasPay sandbox connectivity via GET only; no payment, no secrets printed."

    def handle(self, *args, **options):
        if not saspay.probe_enabled():
            raise CommandError("SasPay sandbox: une clé sk_test_ en développement est requise, paiement réel désactivé.")
        try:
            saspay.probe()
        except saspay.ProbeError as exc:
            raise CommandError(f"SasPay sandbox : {exc}. Aucun paiement créé.") from None
        except saspay.ProviderUnavailable:
            raise CommandError("SasPay sandbox: connexion ou réponse non validée. Vérifiez la clé Paiement, les autorisations et la connectivité. Aucun paiement créé.") from None
        self.stdout.write(self.style.SUCCESS("SasPay sandbox: API GET accessible. Aucune session créée, aucun paiement effectué."))
        self.stdout.write("Ce contrôle ne valide pas le checkout hébergé ni le retour automatique.")
