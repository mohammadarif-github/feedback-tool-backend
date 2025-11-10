# user/serializers.py
import logging
import re
from collections import defaultdict
from datetime import timedelta

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.utils.html import strip_tags
from django.utils.timezone import now
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import Notification, User

logger = logging.getLogger(__name__)


class TokenRefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField()
    
    class Meta:
        ref_name = 'TokenRefresh'
        
class TokenRefreshResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    
    class Meta:
        ref_name = 'TokenRefreshResponse'

class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['email'] = user.email
        token['role'] = user.role
        return token
    
    def validate(self, attrs):
        email = attrs.get('email') or attrs.get('username')
        password = attrs.get('password')
        
        logger.info(f"Login attempt for email: {email}")
        
        # Step 1: Check if user exists
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            logger.warning(f"Login failed - user not found: {email}")
            raise serializers.ValidationError("User with this email doesn't exist")
        
        # Step 2: Check if account is active
        if not user.is_active:
            logger.warning(f"Login failed - inactive account: {email}")
            raise serializers.ValidationError("Your account has been deactivated. Please contact support.")
        
        # Step 3: Check password
        authenticated_user = authenticate(username=email, password=password)
        if authenticated_user is None:
            logger.warning(f"Login failed - wrong password: {email}")
            raise serializers.ValidationError("Your password is incorrect")
        
        logger.info(f"Login successful for: {email}")
        data = super().validate(attrs)
        return data

class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(
        required=True,
        help_text="Refresh token to blacklist"
    )
    
    def validate_refresh(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("Refresh token cannot be empty")
        return value.strip()


class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'email', 'first_name', 'last_name', 'role', 'is_active', 'dots_given_count', 'dots_received_count')
        read_only_fields = ('id', 'email', 'role', 'dots_given_count', 'dots_received_count')

class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True, min_length=8)
    confirm_password = serializers.CharField(required=True)
    
    def validate(self, attrs):
        if attrs['new_password'] != attrs['confirm_password']:
            raise serializers.ValidationError("New passwords don't match")
        if attrs['old_password'] == attrs['new_password']:
            raise serializers.ValidationError("New password must be different from the old password")
        return attrs
    
    def validate_new_password(self, value):
        try:
            validate_password(value, user=self.context.get('user'))
        except ValidationError as e:
            raise serializers.ValidationError(list(e.messages))
        return value

class UserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    confirm_password = serializers.CharField(write_only=True)
    
    class Meta:
        model = User
        fields = ('email', 'first_name', 'last_name', 'role', 'password', 'confirm_password')
    
    def validate(self, attrs):
        if attrs['password'] != attrs['confirm_password']:
            raise serializers.ValidationError("Passwords don't match")
        return attrs
    
    def validate_password(self, value):
        try:
            validate_password(value, user=None)
        except ValidationError as e:
            raise serializers.ValidationError(list(e.messages))
        return value
    
    def validate_email(self, value):
        if not value.endswith('@lexaeon.com'):
            raise serializers.ValidationError("Only lexaeon.com email addresses are allowed")
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("User with this email already exists")
        return value
    
    def validate_first_name(self, value):
        return clean_name_field(value, 'first_name')
    
    def validate_last_name(self, value):
        return clean_name_field(value, 'last_name')
    
    def create(self, validated_data):
        validated_data.pop('confirm_password')
        password = validated_data.pop('password')
        
        user = User.objects.create_user(**validated_data)
        user.set_password(password)
        user.save()
        return user

class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'role', 'is_active')
        
    def validate_first_name(self, value):
        return clean_name_field(value, 'first_name')
    
    def validate_last_name(self, value):
        return clean_name_field(value, 'last_name')
    
    def validate(self, attrs):
        """Validate that we don't deactivate the last admin"""
        user = self.instance
        
        # Check if we're trying to deactivate an admin
        if 'is_active' in attrs and not attrs['is_active'] and user.role == 'admin':
            can_proceed, error_message = user.can_be_deactivated_or_deleted()
            if not can_proceed:
                raise serializers.ValidationError({'is_active': error_message})
        
        # Check if we're trying to change admin role to something else
        if 'role' in attrs and attrs['role'] != 'admin' and user.role == 'admin':
            other_active_admins = User.objects.filter(
                role='admin',
                is_active=True
            ).exclude(id=user.id).count()
            
            if other_active_admins == 0:
                raise serializers.ValidationError({
                    'role': "Cannot change role of the last admin user. At least one admin must remain in the system."
                })
        
        return attrs

class UserListSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'email', 'first_name', 'last_name', 'role', 'is_active', 
                 'dots_given_count', 'dots_received_count', 'date_joined', 'last_login')
        read_only_fields = ('id', 'dots_given_count', 'dots_received_count', 'date_joined', 'last_login')

class AdminPasswordResetSerializer(serializers.Serializer):
    new_password = serializers.CharField(
        min_length=8,
        write_only=True,
        help_text="New password (minimum 8 characters)"
    )
    confirm_password = serializers.CharField(
        write_only=True,
        help_text="Confirm the new password"
    )
    
    def validate(self, attrs):
        if attrs['new_password'] != attrs['confirm_password']:
            raise serializers.ValidationError("Passwords don't match")
        return attrs
    
    def validate_new_password(self, value):
        # Get user from context if available
        user = self.context.get('user')
        try:
            validate_password(value, user)
        except ValidationError as e:
            raise serializers.ValidationError(list(e.messages))
        return value

class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField(
        required=True,
        help_text="Email address to send password reset link to"
    )

class ResetPasswordSerializer(serializers.Serializer):
    token = serializers.CharField(
        required=True,
        help_text="Password reset token from email"
    )
    email = serializers.EmailField(
        required=True,
        help_text="Email address of the user"
    )
    new_password = serializers.CharField(
        required=True,
        min_length=8,
        write_only=True,
        help_text="New password (minimum 8 characters with complexity requirements)"
    )
    confirm_password = serializers.CharField(
        required=True,
        write_only=True,
        help_text="Confirm the new password"
    )
    
    def validate(self, attrs):
        if attrs['new_password'] != attrs['confirm_password']:
            raise serializers.ValidationError("Passwords don't match")
        return attrs
    
    def validate_new_password(self, value):
        try:
            validate_password(value, user=None)
        except ValidationError as e:
            raise serializers.ValidationError(list(e.messages))
        return value
    
class NotificationSerializer(serializers.ModelSerializer):
    giver_name = serializers.SerializerMethodField()
    message = serializers.SerializerMethodField()
    time_ago = serializers.SerializerMethodField()
    dot_counts = serializers.SerializerMethodField()
    
    class Meta:
        model = Notification
        fields = (
            'id', 'message', 'time_ago', 'is_read', 
            'giver_name', 'dot_counts', 'notification_type'
        )
    
    def get_giver_name(self, obj):
        if obj.dots_given and obj.dots_given.giver:
            giver = obj.dots_given.giver
            return f"{giver.first_name}".strip() or giver.email.split('@')[0]
        return "Unknown"
    
    def get_message(self, obj):
        # Use stored message if available (for new notifications)
        if obj.message:
            return obj.message
            
        # Fallback to dynamic generation (for old notifications)
        if obj.notification_type == 'dot_quality_updated':
            if obj.dots_given and obj.dots_given.receiver:
                receiver = obj.dots_given.receiver
                receiver_name = f"{receiver.first_name} {receiver.last_name}".strip() or receiver.email.split('@')[0]
                quality = obj.dots_given.dot_quality
                return f"Your dots to {receiver_name} were marked as {quality}"
            return "Your dots quality was updated"
        else:
            giver_name = self.get_giver_name(obj)
            return f"{giver_name} dotted you"
    
    def get_time_ago(self, obj):
        """Return human-readable time difference"""
        
        
        time_diff = now() - obj.created_at
        
        if time_diff < timedelta(minutes=1):
            return "just now"
        elif time_diff < timedelta(hours=1):
            minutes = int(time_diff.total_seconds() / 60)
            return f"{minutes} minute{'s' if minutes > 1 else ''} ago"
        elif time_diff < timedelta(days=1):
            hours = int(time_diff.total_seconds() / 3600)
            return f"{hours} hour{'s' if hours > 1 else ''} ago"
        elif time_diff < timedelta(days=7):
            days = time_diff.days
            return f"{days} day{'s' if days > 1 else ''} ago"
        else:
            return obj.created_at.strftime("%b %d at %I:%M %p")
    
    def get_dot_counts(self, obj):
        """Get count of each dot type for this notification"""
        if not obj.dots_given:
            return {"thumbs_up": 0, "ok": 0, "loop": 0}
        
        # Get all dot details for this dots_given instance
        dot_details = obj.dots_given.details.values('dot_type__type').annotate(
            count=Count('id')
        )
        
        counts = defaultdict(int)
        for detail in dot_details:
            counts[detail['dot_type__type']] = detail['count']
        
        return {
            "thumbs_up": counts.get("thumbs_up", 0),
            "ok": counts.get("ok", 0), 
            "loop": counts.get("loop", 0)
        }

class NotificationListSerializer(serializers.Serializer):
    """Response serializer for notification list"""
    unread_count = serializers.IntegerField()
    notifications = NotificationSerializer(many=True)
    
    def get_message(self, obj):
        if obj.notification_type == 'dot_quality_updated':
            quality = obj.dots_given.dot_quality
            receiver_name = obj.dots_given.receiver.first_name
            return f"Your dots to {receiver_name} were marked as {quality}"
        else:
            giver_name = obj.dots_given.giver.first_name
            return f"{giver_name} dotted you"
    
    

class MarkAllReadResponseSerializer(serializers.Serializer):
    """Response serializer for mark all as read"""
    message = serializers.CharField()
    marked_count = serializers.IntegerField()
    


def clean_name_field(value, field_name):
    """Helper method to clean and validate name fields"""
    if not value:
        return value
        
    # Strip HTML tags and trim whitespace
    cleaned_value = strip_tags(value).strip()
    
    # Basic length validation
    if len(cleaned_value) < 1:
        raise serializers.ValidationError(f"{field_name} cannot be empty")
    
    if len(cleaned_value) > 50:
        raise serializers.ValidationError(f"{field_name} is too long (max 50 characters)")
    
    name_pattern = r'^[a-zA-ZÀ-ÿ\u0100-\u017F\u0180-\u024F\s\'\-\.]+$'
    
    if not re.match(name_pattern, cleaned_value):
        raise serializers.ValidationError(f"{field_name} contains invalid characters")
    
    # Check for suspicious injection patterns
    suspicious_patterns = [
        r'<script.*?>',    # Script tags
        r'javascript:',    # JavaScript protocol
        r'on\w+\s*=',     # Event handlers (onclick, onload, etc.)
        r'DROP\s+TABLE',   # SQL injection
        r'SELECT\s+\*',    # SQL injection
        r'UNION\s+SELECT', # SQL injection
        r'INSERT\s+INTO',  # SQL injection
        r'DELETE\s+FROM',  # SQL injection
        r'UPDATE\s+SET',   # SQL injection
        r'--',             # SQL comments
        r'/\*.*?\*/',      # SQL block comments
        r'eval\s*\(',      # JavaScript eval
        r'expression\s*\(', # CSS expression
    ]
    
    for pattern in suspicious_patterns:
        if re.search(pattern, cleaned_value, re.IGNORECASE):
            raise serializers.ValidationError(f"Invalid characters detected in {field_name}")
    
    return cleaned_value


def clean_label_field(value, field_name):
    """Helper method to clean and validate label fields - more permissive than name fields"""
    if not value:
        return value
        
    # Strip HTML tags and trim whitespace
    cleaned_value = strip_tags(value).strip()
    
    # Basic length validation
    if len(cleaned_value) < 1:
        raise serializers.ValidationError(f"{field_name} cannot be empty")
    
    if len(cleaned_value) > 200:
        raise serializers.ValidationError(f"{field_name} is too long (max 200 characters)")
    
    # More permissive pattern for labels - allows most printable characters except dangerous ones
    # Allows letters, numbers, spaces, common punctuation, quotes, colons, etc.
    label_pattern = r'^[a-zA-ZÀ-ÿ\u0100-\u017F\u0180-\u024F0-9\s\'\"\-\.\,\!\?\:\;\(\)\[\]\{\}]+$'
    
    if not re.match(label_pattern, cleaned_value):
        raise serializers.ValidationError(f"{field_name} contains invalid characters")
    
    # Check for suspicious injection patterns (same as name fields)
    suspicious_patterns = [
        r'<script.*?>',    # Script tags
        r'javascript:',    # JavaScript protocol
        r'on\w+\s*=',     # Event handlers (onclick, onload, etc.)
        r'DROP\s+TABLE',   # SQL injection
        r'SELECT\s+\*',    # SQL injection
        r'UNION\s+SELECT', # SQL injection
        r'INSERT\s+INTO',  # SQL injection
        r'DELETE\s+FROM',  # SQL injection
        r'UPDATE\s+SET',   # SQL injection
        r'--',             # SQL comments
        r'/\*.*?\*/',      # SQL block comments
        r'eval\s*\(',      # JavaScript eval
        r'expression\s*\(', # CSS expression
    ]
    
    for pattern in suspicious_patterns:
        if re.search(pattern, cleaned_value, re.IGNORECASE):
            raise serializers.ValidationError(f"Invalid characters detected in {field_name}")
    
    return cleaned_value
