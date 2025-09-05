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
    label_id = serializers.IntegerField()
    dot_type_name = serializers.CharField(max_length=50)
    
    def validate(self, attrs):
        # Validate label exists in that category
        try:
            label = DotsLabel.objects.get(id=attrs['label_id'])
        except DotsLabel.DoesNotExist:
            raise serializers.ValidationError(f"Label with ID '{attrs['label_id']}' not found")
        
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
    receiver_id = serializers.IntegerField()
    comment = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    details = DotsDetailsCreateSerializer(many=True)

    def validate_receiver_id(self, value):
        try:
            User.objects.get(id=value, is_active=True)
        except User.DoesNotExist:
            raise serializers.ValidationError("User with this ID not found or inactive")
        return value
    
    def validate_details(self, value):
        if not value:
            raise serializers.ValidationError("At least one dot detail is required")
        if len(value) > 5:
            raise serializers.ValidationError("Maximum 5 dot details allowed")
        
        label_ids = [detail['label_id'] for detail in value]
        duplicates = [x for x in set(label_ids) if label_ids.count(x) > 1]
        if duplicates:
            raise serializers.ValidationError(f"Duplicate attributes not allowed: {duplicates}")
        
        return value
    
    def validate(self, attrs):
        request = self.context.get('request')
        if request and attrs['receiver_id'] == request.user.id:
            raise serializers.ValidationError("You cannot give dots to yourself")
        return attrs
    
    def create(self, validated_data):
        request = self.context.get('request')
        details_data = validated_data.pop('details')

        # Get receiver by ID
        receiver = User.objects.get(id=validated_data['receiver_id'])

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
    label_id = serializers.IntegerField()
    dot_type_name = serializers.CharField(source='dot_type.type', read_only=True)
    
    class Meta:
        model = DotsDetails
        fields = ('id', 'label_id', 'dot_type_name')

class DotsGivenResponseSerializer(serializers.ModelSerializer):
    giver_id = serializers.IntegerField(source='giver.id', read_only=True)
    giver_name = serializers.SerializerMethodField()
    giver_email = serializers.CharField(source='giver.email', read_only=True)
    receiver_id = serializers.IntegerField(source='receiver.id', read_only=True)
    receiver_name = serializers.SerializerMethodField()
    receiver_email = serializers.CharField(source='receiver.email', read_only=True)
    details = DotsDetailsResponseSerializer(many=True, read_only=True)
    
    class Meta:
        model = DotsGiven
        fields = ('id', 'giver_name', 'giver_email', 'receiver_name', 'receiver_email', 
                 'comment', 'details', 'created_at', 'giver_id', 'receiver_id')
    
    def get_giver_name(self, obj):
        return f"{obj.giver.first_name} {obj.giver.last_name}".strip() or obj.giver.email.split('@')[0]
    
    def get_receiver_name(self, obj):
        return f"{obj.receiver.first_name} {obj.receiver.last_name}".strip() or obj.receiver.email.split('@')[0]
    
class DotsTransactionDetailSerializer(serializers.ModelSerializer):
    giver_name = serializers.SerializerMethodField()
    receiver_name = serializers.SerializerMethodField()
    details = DotsDetailsResponseSerializer(many=True, read_only=True)
    
    class Meta:
        model = DotsGiven
        fields = ('id', 'giver_name', 'receiver_name', 'giver_id', 'receiver_id', 'comment', 'details', 'created_at')
    
    def get_giver_name(self, obj):
        return f"{obj.giver.first_name} {obj.giver.last_name}".strip() or obj.giver.email.split('@')[0]
    
    def get_receiver_name(self, obj):
        return f"{obj.receiver.first_name} {obj.receiver.last_name}".strip() or obj.receiver.email.split('@')[0]
    
class UserSummaryWithSentimentSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    email = serializers.EmailField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    full_name = serializers.CharField()
    total_dots = serializers.IntegerField()
    thumbs_up_count = serializers.IntegerField()
    okay_count = serializers.IntegerField()
    loop_count = serializers.IntegerField()

class AttributeSummaryWithSentimentSerializer(serializers.Serializer):
    label_text = serializers.CharField()
    category_name = serializers.CharField()
    total_count = serializers.IntegerField()
    thumbs_up_count = serializers.IntegerField()
    okay_count = serializers.IntegerField()
    loop_count = serializers.IntegerField()

class DotsSummaryResponseSerializer(serializers.Serializer):
    # Summary stats with sentiment breakdown
    total_dots_given = serializers.IntegerField()
    total_dots_received = serializers.IntegerField()
    dots_given_by_type = serializers.DictField()
    dots_received_by_type = serializers.DictField()
    last_dot_given = serializers.DateTimeField(allow_null=True)
    last_dot_received = serializers.DateTimeField(allow_null=True)
    
    # Top users with sentiment breakdown
    most_dots_received_from = UserSummaryWithSentimentSerializer(many=True)
    most_dots_given_to = UserSummaryWithSentimentSerializer(many=True)
    
    # Top attributes with sentiment breakdown
    top_attributes_received = AttributeSummaryWithSentimentSerializer(many=True)
    top_attributes_given = AttributeSummaryWithSentimentSerializer(many=True)
    
    # Detailed transactions
    dots_received_details = DotsTransactionDetailSerializer(many=True)
    dots_given_details = DotsTransactionDetailSerializer(many=True)