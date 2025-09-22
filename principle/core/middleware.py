# Create new file: core/middleware.py

import jwt
from django.conf import settings
from django.http import JsonResponse
from rest_framework_simplejwt.authentication import JWTAuthentication
from user.models import BlacklistedAccessToken


class AccessTokenBlacklistMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        auth_header = request.META.get('HTTP_AUTHORIZATION')
        
        if auth_header and auth_header.startswith('Bearer '):
            token = auth_header.split(' ')[1]
            
            try:
                unverified_payload = jwt.decode(
                    token, 
                    options={"verify_signature": False}
                )
                jti = unverified_payload.get('jti')
                
                if jti:
                    if BlacklistedAccessToken.objects.filter(jti=jti).exists():
                        return JsonResponse(
                            {'error': 'Token has been revoked'}, 
                            status=401
                        )
            except jwt.DecodeError:
                pass # nosec
        
        response = self.get_response(request)
        return response