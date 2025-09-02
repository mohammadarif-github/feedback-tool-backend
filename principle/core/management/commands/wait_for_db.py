import time

import structlog
from django.core.management.base import BaseCommand
from django.db.utils import OperationalError
from psycopg2 import OperationalError as Psycopg2OpError

# Initialize structured logger
logger = structlog.get_logger('api.database')


class Command(BaseCommand):
    """Django Command to wait for database. """

    def handle(self, *args, **options):
        logger.info("Starting database connection wait")
        self.stdout.write("Waiting for database....")
        db_up = False
        attempts = 0
        while db_up is False:
            attempts += 1
            try:
                self.check(databases=["default"])
                db_up = True
                logger.info(
                    "Database connection successful",
                    attempts=attempts,
                    wait_time_seconds=attempts
                )
            except (Psycopg2OpError, OperationalError) as e:
                logger.warning(
                    "Database not ready, retrying",
                    attempt=attempts,
                    error=str(e),
                    error_type=type(e).__name__
                )
                self.stdout.write("Database is not ready.Waiting for 1 second")
                time.sleep(1)
        self.stdout.write(self.style.SUCCESS("Database Avaialable !"))
