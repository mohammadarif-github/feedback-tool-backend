from django.conf import settings
from django.db import models


# Create your models here.
class DotsCategory(models.Model):
    name = models.CharField(max_length=100)
    
    def __str__(self):
        return self.name
    
    class Meta:
        verbose_name_plural = "Dots Categories"

class DotsLabel(models.Model):
    category = models.ForeignKey(DotsCategory, on_delete=models.CASCADE)
    label = models.CharField(max_length=200)
    
    def __str__(self):
        return f"{self.category.name} - {self.label}"

class DotType(models.Model):
    type = models.CharField(max_length=50)  # thumbs_up, okay, loop
    
    def __str__(self):
        return self.type

class DotsGiven(models.Model):
    DOT_QUALITY_CHOICES = [
        ('bad', 'Bad'),
        ('excellent', 'Excellent'),
    ]
    
    giver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='dots_given_by')
    receiver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='dots_received_by')
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    legacy_dot_id = models.CharField(max_length=255, null=True, blank=True, unique=True)
    dot_quality = models.CharField(max_length=15, choices=DOT_QUALITY_CHOICES, null=True, blank=True)
    
    def __str__(self):
        return f"{self.giver.email} → {self.receiver.email}"
    
    class Meta:
        verbose_name_plural = "Dots Given"
        indexes = [
            models.Index(fields=['created_at']),  # For time-based queries
            models.Index(fields=['giver', 'created_at']),  # Dots given by user, sorted by time
            models.Index(fields=['receiver', 'created_at']),  # Dots received by user, sorted by time
        ]

class DotsDetails(models.Model):
    dot = models.ForeignKey(DotsGiven, on_delete=models.CASCADE, related_name='details')
    label = models.ForeignKey(DotsLabel, on_delete=models.CASCADE)
    dot_type = models.ForeignKey(DotType, on_delete=models.CASCADE)
    
    def __str__(self):
        return f"{self.label.label} - {self.dot_type.type}"
    
    class Meta:
        verbose_name_plural = "Dots Details"
        indexes = [
            models.Index(fields=['label', 'dot_type']),  # Common filtering combination
            models.Index(fields=['dot']),  # For efficient joins with DotsGiven
        ]