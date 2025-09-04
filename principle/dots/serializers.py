from rest_framework import serializers
from user.models import User

from .models import DotsCategory, DotsDetails, DotsGiven, DotsLabel, DotType


class CSVUploadSerializer(serializers.Serializer):
    file = serializers.FileField(
        required=True,
        allow_empty_file=False,
        help_text="Upload a CSV file"
    )

    def validate_file(self, value):
        # Check if file is CSV
        if not value.name.endswith('.csv'):
            raise serializers.ValidationError("File must be a CSV")

        # Check file size (optional, set to 5MB)
        if value.size > 15 * 1024 * 1024:  # 15MB limit
            raise serializers.ValidationError(
                "File too large. Size should not exceed 5MB.")

        return value

class DotsLabelNestedSerializer(serializers.ModelSerializer):
    class Meta:
        model = DotsLabel
        fields = ('id', 'label')

class DotsCategoryWithLabelsSerializer(serializers.ModelSerializer):
    labels = DotsLabelNestedSerializer(many=True, read_only=True, source='dotslabel_set')
    
    class Meta:
        model = DotsCategory
        fields = ('id', 'name', 'labels')


class DotsDetailsCreateSerializer(serializers.Serializer):
    category_name = serializers.CharField(max_length=100)
    label_text = serializers.CharField(max_length=200)
    dot_type_name = serializers.CharField(max_length=50)
    
    def validate(self, attrs):
        # Validate category exists
        try:
            category = DotsCategory.objects.get(name=attrs['category_name'])
        except DotsCategory.DoesNotExist:
            raise serializers.ValidationError(f"Category '{attrs['category_name']}' not found")
        
        # Validate label exists in that category
        try:
            label = DotsLabel.objects.get(category=category, label=attrs['label_text'])
        except DotsLabel.DoesNotExist:
            raise serializers.ValidationError(f"Label '{attrs['label_text']}' not found in category '{attrs['category_name']}'")
        
        # Validate dot type exists
        try:
            dot_type = DotType.objects.get(type=attrs['dot_type_name'])
        except DotType.DoesNotExist:
            raise serializers.ValidationError(f"Dot type '{attrs['dot_type_name']}' not found")
        
        # Store the actual objects for later use
        attrs['_label_obj'] = label
        attrs['_dot_type_obj'] = dot_type
        
        return attrs

class DotsGivenCreateSerializer(serializers.Serializer):
    receiver_email = serializers.EmailField()
    comment = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    details = DotsDetailsCreateSerializer(many=True)
    
    def validate_receiver_email(self, value):
        try:
            receiver = User.objects.get(email=value, is_active=True)
        except User.DoesNotExist:
            raise serializers.ValidationError("User with this email not found or inactive")
        return value
    
    def validate_details(self, value):
        if not value:
            raise serializers.ValidationError("At least one dot detail is required")
        if len(value) > 5:
            raise serializers.ValidationError("Maximum 5 dot details allowed")
        return value
    
    def validate(self, attrs):
        request = self.context.get('request')
        if request and attrs['receiver_email'] == request.user.email:
            raise serializers.ValidationError("You cannot give dots to yourself")
        return attrs
    
    def create(self, validated_data):
        request = self.context.get('request')
        details_data = validated_data.pop('details')
        
        # Get receiver by email
        receiver = User.objects.get(email=validated_data['receiver_email'])
        
        # Create DotsGiven
        dots_given = DotsGiven.objects.create(
            giver=request.user,
            receiver=receiver,
            comment=validated_data.get('comment', '')
        )
        
        # Create DotsDetails using the validated objects
        for detail_data in details_data:
            DotsDetails.objects.create(
                dot=dots_given,
                label=detail_data['_label_obj'],
                dot_type=detail_data['_dot_type_obj']
            )
        
        return dots_given
    
class DotsDetailsResponseSerializer(serializers.ModelSerializer):
    label_text = serializers.CharField(source='label.label', read_only=True)
    category_name = serializers.CharField(source='label.category.name', read_only=True)
    dot_type_name = serializers.CharField(source='dot_type.type', read_only=True)
    
    class Meta:
        model = DotsDetails
        fields = ('id', 'label_text', 'category_name', 'dot_type_name')

class DotsGivenResponseSerializer(serializers.ModelSerializer):
    giver_name = serializers.SerializerMethodField()
    giver_email = serializers.CharField(source='giver.email', read_only=True)
    receiver_name = serializers.SerializerMethodField()
    receiver_email = serializers.CharField(source='receiver.email', read_only=True)
    details = DotsDetailsResponseSerializer(many=True, read_only=True)
    
    class Meta:
        model = DotsGiven
        fields = ('id', 'giver_name', 'giver_email', 'receiver_name', 'receiver_email', 
                 'comment', 'details', 'created_at')
    
    def get_giver_name(self, obj):
        return f"{obj.giver.first_name} {obj.giver.last_name}".strip() or obj.giver.email.split('@')[0]
    
    def get_receiver_name(self, obj):
        return f"{obj.receiver.first_name} {obj.receiver.last_name}".strip() or obj.receiver.email.split('@')[0]