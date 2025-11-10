import secrets
from datetime import timedelta

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from dots.models import DotsDetails, DotsGiven


# Create your models here.
class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Email is required')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user
    
    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(email, password, **extra_fields)

class User(AbstractUser):
    ROLE_CHOICES = [
        ('team_member', 'Team Member'),
        ('manager', 'Manager'),
        ('admin', 'Admin/CEO'),
        ('system', 'System User'),
    ]
    
    username = None
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=30, blank=True)
    last_name = models.CharField(max_length=30, blank=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='team_member')
    
    # Google OAuth fields
    google_id = models.CharField(max_length=100, blank=True, null=True, unique=True)
    is_google_user = models.BooleanField(default=False)
    
    last_dots_given = models.DateTimeField(null=True, blank=True)
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []
    
    objects = UserManager()
    
    def is_system_user(self):
        return self.role == 'system'
    
    def can_be_deactivated_or_deleted(self):
        """
        Check if this user can be safely deactivated or deleted.
        Returns (can_proceed, error_message)
        """
        if self.role != 'admin':
            return True, None
        
        # Count other active admin users (excluding current user)
        other_active_admins = User.objects.filter(
            role='admin',
            is_active=True
        ).exclude(id=self.id).count()
        
        if other_active_admins == 0:
            return False, "Cannot deactivate/delete the last admin user. At least one admin must remain active in the system."
        
        return True, None
    
    @property
    def dots_given_count(self):
        return DotsDetails.objects.filter(dot__giver=self).count()

    @property  
    def dots_received_count(self):
        return DotsDetails.objects.filter(dot__receiver=self).count()
    
    def __str__(self):
        return self.email

class PasswordResetToken(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    token = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    
    def save(self, *args, **kwargs):
        if not self.token:
            self.token = secrets.token_urlsafe(32)
        if not self.expires_at:
            self.expires_at = timezone.now() + timedelta(minutes=30)
        super().save(*args, **kwargs)
    
    @property
    def is_expired(self):
        return timezone.now() > self.expires_at
    
    @property
    def is_valid(self):
        return not self.is_used and not self.is_expired
    
    def __str__(self):
        return f"Password reset token for {self.user.email}"

class Notification(models.Model):
    dots_given = models.ForeignKey(DotsGiven, on_delete=models.CASCADE, null=True, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications', null=True, blank=True)
    notification_type = models.CharField(
        max_length=20,
        choices=[
            ('dot_received', 'Dot Received'),
            ('dot_quality_updated', 'Dot Quality Updated')
        ],
        default='dot_received'
    )
    message = models.TextField(blank=True, null=True)  # Store the notification message
    
    class Meta:
        indexes = [
            models.Index(fields=['is_read', 'created_at']),
        ] 
    
    def __str__(self):
        return f"Notification for {self.dots_given.receiver.email if self.dots_given else 'Unknown'}"

@receiver(post_save, sender=DotsGiven)
def create_dot_notification(sender, instance, created, **kwargs):
    if created:
        # Create message for dot received notification
        giver = instance.giver
        giver_name = f"{giver.first_name}".strip() or giver.email.split('@')[0]
        message = f"{giver_name} dotted you"
        
        Notification.objects.create(
            dots_given=instance,
            recipient=instance.receiver,
            is_read=False,
            notification_type='dot_received',
            message=message
        )
        
class BlacklistedAccessToken(models.Model):
    jti = models.CharField(max_length=255, unique=True, db_index=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    blacklisted_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()  # When the token naturally expires
    
    class Meta:
        indexes = [
            models.Index(fields=['jti']),
            models.Index(fields=['expires_at']),
        ]
    
    def __str__(self):
        return f"Blacklisted token for {self.user.email}"