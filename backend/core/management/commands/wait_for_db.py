"""Wait for a usable database before applying migrations."""
from time import sleep

from django.core.management.base import BaseCommand, CommandError
from django.db import OperationalError, connections


class Command(BaseCommand):
    help = "Wait for PostgreSQL to accept authenticated SQL queries."

    def handle(self, *args, **options):
        db = connections["default"]
        attempts = 30
        for attempt in range(1, attempts + 1):
            try:
                with db.cursor() as cursor:
                    cursor.execute("SELECT 1")
            except OperationalError:
                db.close()
                if attempt == attempts:
                    raise CommandError(
                        "PostgreSQL unavailable after 30 attempts. Check database logs and configuration."
                    ) from None
                self.stdout.write(f"Waiting for PostgreSQL ({attempt}/{attempts})...")
                sleep(2)
            else:
                self.stdout.write(self.style.SUCCESS("PostgreSQL ready."))
                return
