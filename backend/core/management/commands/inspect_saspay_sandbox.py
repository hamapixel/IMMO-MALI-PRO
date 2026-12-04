from urllib.parse import urlsplit
from django.core.management.base import BaseCommand, CommandError
from payments import saspay
from payments.models import SandboxCheckout


class Command(BaseCommand):
    help = "Read-only inspection of recent uncertain sandbox checkout sessions."

    def handle(self, *args, **options):
        if not saspay.probe_enabled():
            raise CommandError("Clé sandbox requise, paiement réel désactivé.")
        local = list(SandboxCheckout.objects.filter(state="unknown").select_related("intent").order_by("-intent__created_at")[:20])
        if not local:
            self.stdout.write("Aucune demande sandbox incertaine.")
            return
        try:
            result = saspay._request_json("?page_size=20", diagnostic=True)
        except (saspay.ProbeError, saspay.ProviderUnavailable):
            raise CommandError("Lecture sandbox indisponible.") from None
        rows = result.get("results")
        if not isinstance(rows, list):
            raise CommandError("Format de liste inattendu.")
        self.stdout.write(f"Sessions dans la page : {len(rows)}")
        for checkout in local:
            matches = [row for row in rows if isinstance(row, dict) and isinstance(row.get("metadata"), dict) and row["metadata"].get("intent_id") == str(checkout.intent_id)]
            self.stdout.write(f"Demande locale {checkout.intent_id} | {checkout.intent.amount_xof} FCFA | correspondances : {len(matches)}")
            for row in matches:
                status = row.get("status")
                status = status if status in ("PENDING","PAID","CANCELLED","EXPIRED","FAILED") else "INCONNU"
                try:
                    url = urlsplit(row.get("checkout_url") or "")
                    host = url.hostname
                    host = host if host in ("sandbox-checkout.saspay.me", "pay.saspay.me") else "autre ou absent"
                    path_ok = url.path.startswith("/checkout/")
                except (ValueError, TypeError, AttributeError):
                    host, path_ok = "invalide", False
                try:
                    saspay.validate(row, checkout.intent)
                    verified = True
                except saspay.ProviderUnavailable:
                    verified = False
                self.stdout.write(f"  Statut : {status} | domaine : {host} | chemin checkout : {path_ok} | montant/devise/reference conformes : {verified}")
        if result.get("next"):
            self.stdout.write("Liste partielle : d'autres pages existent.")
        self.stdout.write("Lecture seule : aucun paiement créé, aucun état local modifié.")
