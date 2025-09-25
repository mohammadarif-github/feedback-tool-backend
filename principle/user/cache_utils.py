import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache

from .models import BlacklistedAccessToken

User = get_user_model()

class UserCache:
    """Redis cache utilities for user operations"""
    
    @staticmethod
    def get_user_by_email(email):
        """Get user from cache or database"""
        cache_key = f'user_auth:{email}'
        user_data = cache.get(cache_key)
        
        if user_data:
            # Cache hit - reconstruct user object
            try:
                user = User.objects.get(id=user_data['id'])
                return user
            except User.DoesNotExist:
                # User was deleted - clear cache
                cache.delete(cache_key)
                return None
        
        # Cache miss - get from database
        try:
            user = User.objects.get(email=email)
            # Cache user data
            user_data = {
                'id': user.id,
                'email': user.email,
                'is_active': user.is_active,
                'role': user.role,
            }
            cache.set(cache_key, user_data, settings.CACHE_TTL['user_auth'])
            return user
        except User.DoesNotExist:
            # Cache negative result for 5 minutes to prevent repeated DB hits
            cache.set(cache_key, None, 300)
            return None
    
    @staticmethod
    def invalidate_user_cache(email):
        """Clear user cache when user data changes"""
        cache_key = f'user_auth:{email}'
        cache.delete(cache_key)
    
    @staticmethod
    def cache_user_profile(user):
        """Cache user profile data"""
        cache_key = f'user_profile:{user.id}'
        profile_data = {
            'id': user.id,
            'email': user.email,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'role': user.role,
            'dots_given': user.dots_given,
            'dots_received': user.dots_received,
        }
        cache.set(cache_key, profile_data, settings.CACHE_TTL['user_profile'])
        return profile_data
    
    @staticmethod
    def get_user_profile(user_id):
        """Get user profile from cache"""
        cache_key = f'user_profile:{user_id}'
        return cache.get(cache_key)
    
    @staticmethod
    def invalidate_user_profile(user_id):
        """Clear user profile cache"""
        cache_key = f'user_profile:{user_id}'
        cache.delete(cache_key)

class TokenCache:
    """Redis cache utilities for token operations"""
    
    @staticmethod
    def blacklist_token(jti, user, expires_at):
        """Add token to blacklist cache and database"""
        # Add to database
        BlacklistedAccessToken.objects.create(
            jti=jti,
            user=user,
            expires_at=expires_at
        )
        
        # Add to cache
        cache_key = f'blacklist_token:{jti}'
        cache.set(cache_key, True, settings.CACHE_TTL['blacklist_token'])
    
    @staticmethod
    def is_token_blacklisted(jti):
        """Check if token is blacklisted (cache first)"""
        cache_key = f'blacklist_token:{jti}'
        is_blacklisted = cache.get(cache_key)
        
        if is_blacklisted is None:
            # Check database
            is_blacklisted = BlacklistedAccessToken.objects.filter(jti=jti).exists()
            # Cache result
            cache.set(cache_key, is_blacklisted, settings.CACHE_TTL['blacklist_token'])
        
        return is_blacklisted

class NotificationCache:
    """Redis cache utilities for notifications"""
    
    @staticmethod
    def get_unread_count(user_id):
        """Get unread notification count from cache"""
        cache_key = f'notifications_count:{user_id}'
        return cache.get(cache_key)
    
    @staticmethod
    def set_unread_count(user_id, count):
        """Cache unread notification count"""
        cache_key = f'notifications_count:{user_id}'
        cache.set(cache_key, count, settings.CACHE_TTL['notifications'])
    
    @staticmethod
    def invalidate_notifications(user_id):
        """Clear notification cache for user"""
        cache_key = f'notifications_count:{user_id}'
        cache.delete(cache_key)