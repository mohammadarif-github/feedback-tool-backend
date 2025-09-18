# user/serializers.py
import logging
from collections import defaultdict
from datetime import timedelta

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Count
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
        data['user_id'] = self.user.id
        data['email'] = self.user.email
        data['role'] = self.user.role
        return data


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(
        required=True,
        help_text="Refresh token to blacklist"
    )

class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'email', 'first_name', 'last_name', 'role', 'dots_given', 'dots_received')
        read_only_fields = ('id', 'email', 'role', 'dots_given', 'dots_received')
        
class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('first_name', 'last_name')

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

class UserListSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'email', 'first_name', 'last_name', 'role', 'is_active', 
                 'dots_given', 'dots_received', 'date_joined', 'last_login')
        read_only_fields = ('id', 'dots_given', 'dots_received', 'date_joined', 'last_login')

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
            'giver_name', 'dot_counts'
        )
    
    def get_giver_name(self, obj):
        if obj.dots_given and obj.dots_given.giver:
            giver = obj.dots_given.giver
            return f"{giver.first_name}".strip() or giver.email.split('@')[0]
        return "Unknown"
    
    def get_message(self, obj):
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

class MarkAllReadResponseSerializer(serializers.Serializer):
    """Response serializer for mark all as read"""
    message = serializers.CharField()
    marked_count = serializers.IntegerField()
    
