import time
from django.core.management.base import BaseCommand
from django.db.utils import OperationalError
from psycopg2 import OperationalError as Psycopg2OpError


class Command(BaseCommand):
    """Django Command to wait for database. """

    def handle(self, *args, **options):
        self.stdout.write("Waiting for database....")
        db_up = False
        attempts = 0
        while db_up is False:
            attempts += 1
            try:
                self.check(databases=["default"])
                db_up = True
            except (Psycopg2OpError, OperationalError) as e:
                self.stdout.write(f"Database not ready, retrying ({attempts})...")
                self.stdout.write(f"Error type: {type(e).__name__}")
                self.stdout.write("Database is not ready. Waiting for 1 second")
                time.sleep(1)
        self.stdout.write(self.style.SUCCESS("Database Available!"))
