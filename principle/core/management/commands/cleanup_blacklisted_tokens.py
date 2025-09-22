# Create user/management/commands/cleanup_blacklisted_tokens.py

from django.core.management.base import BaseCommand
from django.utils import timezone
from user.models import BlacklistedAccessToken


class Command(BaseCommand):
    help = 'Clean up expired blacklisted access tokens'

    def handle(self, *args, **options):
        now = timezone.now()
        
        # Delete tokens that have naturally expired
        deleted_count, _ = BlacklistedAccessToken.objects.filter(
            expires_at__lt=now
        ).delete()
        
        self.stdout.write(
            self.style.SUCCESS(
                f'Successfully cleaned up {deleted_count} expired blacklisted tokens'
            )
        )