from urllib.parse import urlsplit
from django.db import transaction, IntegrityError
from django.utils import timezone
from organizations.services import audit
from django.core.management.base import BaseCommand, CommandError
from payments import saspay
from payments.models import SandboxCheckout


class Command(BaseCommand):
    help = "Inspect uncertain sandbox sessions; optionally recover verified existing sessions locally."

    def add_arguments(self, parser):
        parser.add_argument("--recover", action="store_true", help="Reattach verified existing sandbox sessions; never POST to SasPay.")

    def handle(self, *args, **options):
        recover = options["recover"]
        if not saspay.probe_enabled() or (recover and not saspay.enabled()):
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
        recovered = 0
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
                    try:
                        saspay.sandbox_checkout_url(row)
                        path_ok = True
                    except saspay.ProviderUnavailable:
                        path_ok = False
                except (ValueError, TypeError, AttributeError):
                    host, path_ok = "invalide", False
                try:
                    saspay.validate(row, checkout.intent)
                    verified = True
                except saspay.ProviderUnavailable:
                    verified = False
                self.stdout.write(f"  Statut : {status} | domaine : {host} | chemin checkout : {path_ok} | montant/devise/reference conformes : {verified}")
            if recover:
                if len(matches) != 1 or result.get("next"):
                    self.stdout.write("  Rapprochement non effectué : liste incomplète ou correspondance non unique.")
                    continue
                try:
                    token = saspay.validate(matches[0], checkout.intent)
                    detail = saspay.request_json(token + "/")
                    saspay.validate(detail, checkout.intent, token)
                    state = saspay.confirm_invoice(token, checkout.intent)
                    if state == "pending":
                        if detail.get("status") != "PENDING":
                            raise saspay.ProviderUnavailable()
                        url = saspay.sandbox_checkout_url(detail)
                    else:
                        url = ""
                    with transaction.atomic():
                        current = SandboxCheckout.objects.select_for_update().get(pk=checkout.pk)
                        if current.state != "unknown" or current.token:
                            continue
                        current.token = token
                        current.checkout_url = url
                        current.state = state
                        current.checked_at = timezone.now()
                        current.save(update_fields=["token","checkout_url","state","checked_at"])
                        audit(checkout.intent.organization,checkout.intent.payer,"payment.sandbox_recovered",checkout.intent_id,{"state":state})
                    recovered += 1
                    self.stdout.write(f"  Session récupérée : {state}.")
                except (saspay.ProviderUnavailable, IntegrityError):
                    self.stdout.write("  Rapprochement refusé : confirmation ou URL non conforme.")
        if result.get("next"):
            self.stdout.write("Liste partielle : d'autres pages existent.")
        if recover:
            self.stdout.write(f"Sessions récupérées : {recovered}. Aucun paiement créé, aucun abonnement activé.")
        else:
            self.stdout.write("Lecture seule : aucun paiement créé, aucun état local modifié.")
