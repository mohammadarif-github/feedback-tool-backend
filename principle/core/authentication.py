from django.contrib.auth import get_user_model
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed


class AdminSessionAuthentication(BaseAuthentication):
    def authenticate(self, request):
        user = getattr(request._request, 'user', None)

        if not user or not user.is_authenticated or not user.is_superuser:
            raise AuthenticationFailed('Admin access required')

        return (user, None)

    def authenticate_header(self, request):
        return 'Session'
