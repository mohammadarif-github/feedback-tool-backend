import logging
import uuid

from rest_framework import serializers
from user.models import User
from user.serializers import clean_label_field, clean_name_field

from .models import DotsCategory, DotsDetails, DotsGiven, DotsLabel, DotType

# Set up logger
logger = logging.getLogger('api.business')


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
            logger.error(f"Label ID {attrs['label_id']} not found")
            raise serializers.ValidationError(f"Label with ID '{attrs['label_id']}' not found")
        
        # Validate dot type exists
        try:
            dot_type = DotType.objects.get(type=attrs['dot_type_name'])
        except DotType.DoesNotExist:
            logger.error(f"Dot type '{attrs['dot_type_name']}' not found")
            raise serializers.ValidationError(f"Dot type '{attrs['dot_type_name']}' not found")
        
        # Store the actual objects for later use
        attrs['_label_obj'] = label
        attrs['_dot_type_obj'] = dot_type
        
        return attrs

class DotsGivenCreateSerializer(serializers.Serializer):
    receiver_ids = serializers.ListField(
        child=serializers.IntegerField(),
        min_length=1,
    )
    comment = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    details = DotsDetailsCreateSerializer(many=True)

    def validate_receiver_ids(self, value):
        # Check all receivers exist and are active
        existing_users = User.objects.filter(id__in=value, is_active=True)
        
        if len(existing_users) != len(value):
            existing_ids = set(existing_users.values_list('id', flat=True))
            invalid_ids = set(value) - existing_ids
            logger.error(f"Invalid receiver IDs: {list(invalid_ids)}")
            raise serializers.ValidationError(f"Users not found or inactive: {list(invalid_ids)}")
        
        # Check for duplicates
        if len(set(value)) != len(value):
            raise serializers.ValidationError("Duplicate receiver IDs not allowed")
        
        return value
    
    def validate_details(self, value):
        """Ensure no duplicate labels in the same dots operation"""
        label_ids = [detail_data['label_id'] for detail_data in value]
        
        if len(set(label_ids)) != len(label_ids):
            seen = set()
            duplicates = set()
            for label_id in label_ids:
                if label_id in seen:
                    duplicates.add(label_id)
                seen.add(label_id)
            
            logger.error(f"Duplicate labels found: {list(duplicates)}")
            raise serializers.ValidationError(
                f"Duplicate labels not allowed in the same dots operation. "
                f"Duplicate label IDs: {list(duplicates)}"
            )
        
        if len(label_ids) > 5:
            logger.error("More than 5 labels provided")
            raise serializers.ValidationError("A maximum of 5 labels can be assigned per dots operation")
        
        return value
    
    def validate(self, attrs):
        request = self.context.get('request')
        
        # Existing validation: prevent self-dots
        if request and request.user.id in attrs['receiver_ids']:
            raise serializers.ValidationError("You cannot give dots to yourself")
        
        # NEW FEATURE: Consecutive dots restriction
        # Only apply restriction for single recipient submissions
        if request and len(attrs['receiver_ids']) == 1:
            validate_consecutive_dots_restriction(request.user, attrs['details'])
        
        return attrs
    
    def create(self, validated_data):
        request = self.context.get('request')
        details_data = validated_data.pop('details')
        receiver_ids = validated_data.pop('receiver_ids')
        
        logger.info(f"Creating dots for {len(receiver_ids)} receivers")
        created_dots = []
        
        try:
            # Create separate DotsGiven record for each receiver
            for receiver_id in receiver_ids:
                receiver = User.objects.get(id=receiver_id)
                
                dots_given = DotsGiven.objects.create(
                    giver=request.user,
                    receiver=receiver,
                    comment=validated_data.get('comment', ''),
                    legacy_dot_id=f"NEW-{uuid.uuid4()}"
                    
                )
                
                # Create DotsDetails for this specific dots_given
                for detail_data in details_data:
                    DotsDetails.objects.create(
                        dot=dots_given,
                        label=detail_data['_label_obj'],
                        dot_type=detail_data['_dot_type_obj']
                    )
                
                created_dots.append(dots_given)
            
            logger.info(f"Successfully created {len(created_dots)} dots records")
            return created_dots
            
        except Exception as e:
            logger.error(f"Error creating dots: {str(e)}", exc_info=True)
            raise
    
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
    
class DotsGivenMultiResponseSerializer(serializers.Serializer):
    total_recipients = serializers.IntegerField()
    total_dots_given = serializers.IntegerField()
    giver_id = serializers.IntegerField()
    giver_name = serializers.CharField()
    giver_email = serializers.CharField()
    comment = serializers.CharField()
    recipients = DotsGivenResponseSerializer(many=True)
    created_at = serializers.DateTimeField()
    
    def to_representation(self, dots_list):
        if not dots_list:
            return {}
            
        first_dot = dots_list[0]
        total_details = sum(dot.details.count() for dot in dots_list)
        
        return {
            'total_recipients': len(dots_list),
            'total_dots_given': total_details,
            'giver_id': first_dot.giver.id,
            'giver_name': f"{first_dot.giver.first_name} {first_dot.giver.last_name}".strip() or first_dot.giver.email.split('@')[0],
            'giver_email': first_dot.giver.email,
            'comment': first_dot.comment,
            'recipients': [DotsGivenResponseSerializer(dot).data for dot in dots_list],
            'created_at': first_dot.created_at
        }
    
class DotsTransactionDetailSerializer(serializers.ModelSerializer):
    giver_name = serializers.SerializerMethodField()
    receiver_name = serializers.SerializerMethodField()
    giver_is_active = serializers.BooleanField(source='giver.is_active', read_only=True)
    receiver_is_active = serializers.BooleanField(source='receiver.is_active', read_only=True)
    # dot_quality = serializers.SerializerMethodField()
    details = DotsDetailsResponseSerializer(many=True, read_only=True)
    
    class Meta:
        model = DotsGiven
        fields = ('id', 'giver_name', 'giver_is_active', 'receiver_name', 'receiver_is_active', 'giver_id', 'receiver_id', 'dot_quality', 'comment', 'details', 'created_at')
    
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
    
class DotsCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = DotsCategory
        fields = ['id', 'name']
    
    def validate_name(self, value):
        # Apply injection protection and cleaning
        cleaned_value = clean_label_field(value, 'category name')
        
        # Check for duplicates using cleaned value
        queryset = DotsCategory.objects.filter(name__iexact=cleaned_value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        
        if queryset.exists():
            raise serializers.ValidationError("A category with this name already exists.")
        
        return cleaned_value

class DotsLabelSerializer(serializers.ModelSerializer):
    class Meta:
        model = DotsLabel
        fields = ['id', 'category', 'label']
    
    def validate_label(self, value):
        # Apply injection protection and cleaning to label text
        return clean_label_field(value, 'label')
        
    def validate(self, data):
        # The label has already been cleaned by validate_label
        cleaned_label = data['label']
        
        # Check for duplicate label across ALL categories (not just same category)
        queryset = DotsLabel.objects.filter(
            label__iexact=cleaned_label
        )
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
            
        if queryset.exists():
            existing_label = queryset.first()
            raise serializers.ValidationError(
                f"This label already exists in the '{existing_label.category.name}' category. "
                "Labels must be unique across all categories."
            )
        return data

    
class DotsDetailsUpdateSerializer(serializers.Serializer):
    label_id = serializers.IntegerField()
    dot_type_name = serializers.CharField()
    
    def validate_label_id(self, value):
        try:
            label = DotsLabel.objects.get(id=value)
            return value
        except DotsLabel.DoesNotExist:
            raise serializers.ValidationError("Invalid label ID")
    
    def validate_dot_type_name(self, value):
        try:
            dot_type = DotType.objects.get(type=value)
            return value
        except DotType.DoesNotExist:
            raise serializers.ValidationError("Invalid dot type")
    
    def validate(self, attrs):
        # Store the actual objects like in your create serializer
        attrs['_label_obj'] = DotsLabel.objects.get(id=attrs['label_id'])
        attrs['_dot_type_obj'] = DotType.objects.get(type=attrs['dot_type_name'])
        return attrs

class DotQualityUpdateSerializer(serializers.Serializer):
    dot_quality = serializers.ChoiceField(choices=[('bad', 'Bad'), ('excellent', 'Excellent')])

class DotsGivenUpdateSerializer(serializers.ModelSerializer):
    details = DotsDetailsUpdateSerializer(many=True)
    
    class Meta:
        model = DotsGiven
        fields = ('id', 'comment', 'details')
        read_only_fields = ('id', 'giver', 'receiver', 'created_at', 'updated_at')
    
    def validate(self, attrs):
        request = self.context.get('request')
        if request and self.instance and self.instance.giver != request.user:
            raise serializers.ValidationError("You can only edit dots you gave")
        return attrs
    
    def update(self, instance, validated_data):
        details_data = validated_data.pop('details', [])
        
        instance.comment = validated_data.get('comment', instance.comment)
        instance.save()
        
        self._update_details(instance, details_data)
        
        return instance
        
    
    def _update_details(self, dots_given, details_data):
        current_details = {detail.id: detail for detail in dots_given.details.all()}
        updated_detail_ids = set()
        
        for detail_data in details_data:
            detail_id = detail_data.get('id')
            
            if detail_id and detail_id in current_details:
                # Update existing detail
                detail = current_details[detail_id]
                detail.label = detail_data['_label_obj']
                detail.dot_type = detail_data['_dot_type_obj']
                detail.save()
                updated_detail_ids.add(detail_id)
            else:
                # Create new detail
                new_detail = DotsDetails.objects.create(
                    dot=dots_given,
                    label=detail_data['_label_obj'],
                    dot_type=detail_data['_dot_type_obj']
                )
                updated_detail_ids.add(new_detail.id)
        
        # Delete details that weren't included in the update
        details_to_delete = set(current_details.keys()) - updated_detail_ids
        if details_to_delete:
            DotsDetails.objects.filter(id__in=details_to_delete).delete()

class DotsGivenUpdateResponseSerializer(serializers.Serializer):
    """Response serializer for successful update"""
    message = serializers.CharField()
    updated_dots = DotsGivenResponseSerializer()
    

def validate_consecutive_dots_restriction(user, current_details):
    """
    Validate that user hasn't given only thumbs_up/ok for 3 consecutive submissions.
    If they have, they must include a loop in the current submission to give thumbs_up.
    """
    # Get last 3 dots submitted by the user
    last_dots = DotsGiven.objects.filter(
        giver=user
    ).prefetch_related(
        'details__dot_type'
    ).order_by('-created_at')[:3]
    
    # If user has submitted less than 3 dots, no restriction applies
    if len(last_dots) < 3:
        return
    
    # Check if all last 3 dots contain only thumbs_up/ok (no loop)
    consecutive_no_loop_count = 0
    
    for dot in last_dots:
        dot_types = [detail.dot_type.type for detail in dot.details.all()]
        
        # Check if this dot has any loop
        has_loop = 'loop' in dot_types
        
        if not has_loop:
            # This dot has only thumbs_up/ok
            consecutive_no_loop_count += 1
        else:
            # This dot has a loop, break the consecutive chain
            break
    
    # If all last 3 dots had no loops, apply restriction
    if consecutive_no_loop_count >= 3:
        # Check if current submission contains thumbs_up
        current_dot_types = [detail['dot_type_name'] for detail in current_details]
        current_has_loop = 'loop' in current_dot_types
        
        if not current_has_loop:
            logger.warning(f"User {user.id} blocked: 3 consecutive non-loop dots, trying to submit thumbs_up without loop")
            raise serializers.ValidationError(
                "You have given only thumbs_up/ok feedback in your last 3 submissions. "
                "You must include at least one 'loop' feedback before giving more dots."
            )