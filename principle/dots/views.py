# dots/views.py
import csv
import logging
import math
from datetime import timedelta

import pandas as pd
from core.authentication import AdminSessionAuthentication
from core.pagination import StandardResultsSetPagination
from core.permissions import IsAdminUser, IsBusinessAdmin
from dateutil.relativedelta import relativedelta
from django.db import models, transaction
from django.db.models import (Case, Count, ExpressionWrapper, F, FloatField,
                              Max, Prefetch, When)
from django.db.models.functions import Coalesce, TruncMonth
from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.openapi import OpenApiTypes
from drf_spectacular.utils import (OpenApiExample, OpenApiParameter,
                                   OpenApiResponse, extend_schema)
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework.viewsets import ViewSet
from user.models import User

# Set up logger
logger = logging.getLogger('api.business')
performance_logger = logging.getLogger('api.performance')

from user.models import Notification

from .models import DotsCategory, DotsDetails, DotsGiven, DotsLabel, DotType
from .serializers import (CSVUploadSerializer, DotQualityUpdateSerializer,
                          DotsCategorySerializer,
                          DotsCategoryWithLabelsSerializer,
                          DotsGivenCreateSerializer,
                          DotsGivenMultiResponseSerializer,
                          DotsGivenResponseSerializer,
                          DotsGivenUpdateSerializer, DotsLabelSerializer,
                          DotsSummaryResponseSerializer,
                          DotsTransactionDetailSerializer)


class DotsCategoryWithLabelsView(APIView):
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        summary="Get all categories with their labels",
        description="Returns all dots categories with their associated labels nested underneath",
        responses={
            200: DotsCategoryWithLabelsSerializer(many=True),
            401: OpenApiResponse(description="Authentication required")
        },
        examples=[
            OpenApiExample(
                'Categories with labels response',
                value=[
                    {
                        "id": 1,
                        "name": "Creating Value",
                        "labels": [
                            {"id": 1, "label": "Envisioned a plan all the way through"},
                            {"id": 2, "label": "Delivered on promises made"},
                            {"id": 3, "label": "Came up with a better way"}
                        ]
                    },
                    {
                        "id": 2, 
                        "name": "Communicating Well",
                        "labels": [
                            {"id": 4, "label": "Listened well"},
                            {"id": 5, "label": "Conveyed the full situation"}
                        ]
                    }
                ]
            )
        ]
    )
    def get(self, request):
        categories = DotsCategory.objects.prefetch_related(
            Prefetch('dotslabel_set', queryset=DotsLabel.objects.order_by('id'))
        ).all().order_by('id')
        serializer = DotsCategoryWithLabelsSerializer(categories, many=True)
        return Response(serializer.data)
    
class GiveDotsView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'post_apis'
    
    @extend_schema(
        summary="Give dots to colleagues (single or multiple)",
        description="Give recognition dots to one or more users using the same feedback details. Supports both single and multi-recipient dots giving.",
        request=DotsGivenCreateSerializer,
        responses={
            201: DotsGivenMultiResponseSerializer,
            400: OpenApiResponse(description="Validation errors")
        },
        examples=[
            OpenApiExample(
                'Give dots to single user',
                value={
                    "receiver_ids": [2],
                    "comment": "Great teamwork and communication on the project!",
                    "details": [
                        {
                            "label_id": 1,
                            "dot_type_name": "thumbs_up"
                        },
                        {
                            "label_id": 4,
                            "dot_type_name": "ok"
                        }
                    ]
                },
                request_only=True
            ),
            OpenApiExample(
                'Give dots to multiple users',
                value={
                    "receiver_ids": [2, 3, 5],
                    "comment": "Excellent collaboration on the sprint retrospective!",
                    "details": [
                        {
                            "label_id": 1,
                            "dot_type_name": "thumbs_up"
                        },
                        {
                            "label_id": 7,
                            "dot_type_name": "ok"
                        },
                        {
                            "label_id": 12,
                            "dot_type_name": "loop"
                        }
                    ]
                },
                request_only=True
            )
        ]
    )
    def post(self, request):
        logger.info(f"GiveDotsView called by user {request.user.id} with {len(request.data.get('receiver_ids', []))} recipients")
        
        try:
            serializer = DotsGivenCreateSerializer(data=request.data, context={'request': request})
            
            if serializer.is_valid():
                dots_list = serializer.save()
                logger.info(f"Successfully created {len(dots_list)} dots records")
                
                # Calculate total details across all recipients
                total_details = sum(dot.details.count() for dot in dots_list)
            
                response_serializer = DotsGivenMultiResponseSerializer(dots_list)
                return Response(response_serializer.data, status=status.HTTP_201_CREATED)
            else:
                if 'non_field_errors' in serializer.errors:
                    for error in serializer.errors['non_field_errors']:
                        if 'thumbs_up/ok' in str(error):
                            return Response({
                                'error': str(error)
                            }, status=status.HTTP_400_BAD_REQUEST)
                
                logger.error(f"GiveDotsView validation failed: {serializer.errors}")
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
                
        except Exception as e:
            logger.error(f"GiveDotsView exception: {str(e)}", exc_info=True)
            return Response(
                {'error': 'An unexpected error occurred'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class DotsGivenUpdateAPIView(APIView):
    """
    API for updating a specific DotsGiven record
    Only the giver can edit their dots
    """
    permission_classes = [IsAuthenticated]
    
    def get_object(self, pk):
        """Get the DotsGiven object with permission check"""
        try:
            dots_given = DotsGiven.objects.select_related(
                'giver', 'receiver'
            ).prefetch_related(
                'details__label', 
                'details__dot_type'
            ).get(pk=pk)
            
            # Check if user owns this dots_given
            if dots_given.giver != self.request.user:
                raise PermissionDenied("You can only edit dots you gave")
            
            return dots_given
        except DotsGiven.DoesNotExist:
            raise NotFound("Dots record not found")
    
    @extend_schema(
        summary="Update dots record",
        description="Update comment and details for a specific dots record",
        request=DotsGivenUpdateSerializer,
        responses={
            200: DotsGivenResponseSerializer,
            400: OpenApiResponse(description="Validation error"),
            403: OpenApiResponse(description="Permission denied"),
            404: OpenApiResponse(description="Dots record not found")
        }
    )
    def put(self, request, pk):
        """Update dots record"""
        try:
            dots_given = self.get_object(pk)
            
            serializer = DotsGivenUpdateSerializer(
                dots_given, 
                data=request.data, 
                context={'request': request}
            )
            
            if serializer.is_valid():
                updated_dots = serializer.save()
                
                # REFRESH the object from database to get updated details
                refreshed_dots = DotsGiven.objects.select_related(
                    'giver', 'receiver'
                ).prefetch_related(
                    'details__label', 
                    'details__dot_type'
                ).get(pk=pk)
                
                # Return the refreshed data
                response_serializer = DotsGivenResponseSerializer(
                    refreshed_dots,  # Use refreshed object instead of updated_dots
                    context={'request': request}
                )
                
                logger.info(f"User {request.user.id} updated dots record {pk}")
                return Response(response_serializer.data, status=status.HTTP_200_OK)
            
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            
        except PermissionDenied as e:
            return Response({'error': str(e)}, status=status.HTTP_403_FORBIDDEN)
        except NotFound as e:
            return Response({'error': str(e)}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f"Error updating dots record {pk}: {str(e)}")
            return Response(
                {'error': 'Failed to update dots record'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class DotsQualityUpdateAPIView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    @extend_schema(
    summary="Update dot quality (Admin only)",
    description="Update the quality rating of a specific dot. Only admin users can perform this action.",
    request=DotQualityUpdateSerializer,
    responses={
        200: OpenApiResponse(description="Dot quality updated successfully"),
        400: OpenApiResponse(description="Validation errors"),
        403: OpenApiResponse(description="Admin access required"),
        404: OpenApiResponse(description="DotsGiven not found")
        }
    )
    def put(self, request, pk):
        try:
            dots_given = DotsGiven.objects.get(id=pk)
        except DotsGiven.DoesNotExist:
            return Response({"error": "DotsGiven not found"}, status=status.HTTP_404_NOT_FOUND)
        
        serializer = DotQualityUpdateSerializer(data=request.data)
        if serializer.is_valid():
            quality_value = serializer.validated_data.get('dot_quality')
            
            # Direct assignment - None is already handled properly
            if dots_given.dot_quality != quality_value:
                dots_given.dot_quality = quality_value
                dots_given.save()
                
                # Get receiver name for the message
                receiver = dots_given.receiver
                receiver_name = f"{receiver.first_name} {receiver.last_name}".strip() or receiver.email.split('@')[0]
                
                
                
                if quality_value == 'good':
                    message = f"Your dots to {receiver_name} were marked as excellent."
                    
                elif quality_value == 'bad':
                    
                    message = f"Your dots to {receiver_name} were marked as bad."
                    
                else:
                    message = f"Your dots to {receiver_name} quality was updated."
                
                Notification.objects.create(
                    dots_given=dots_given,
                    recipient=dots_given.giver,
                    notification_type='dot_quality_updated',
                    message=message
                )
            
            # Log admin action
            logger.info(f"Admin {request.user.email} updated dot quality for DotsGiven {pk} to {dots_given.dot_quality}")
            
            return Response({
                "message": "Dot quality updated successfully",
                "dot_given_id": dots_given.id,
                "dot_quality": dots_given.dot_quality
            }, status=status.HTTP_200_OK)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class DotsLabelViewSet(ViewSet):
    authentication_classes = [AdminSessionAuthentication]
    permission_classes = [IsAdminUser]
    parser_classes = (MultiPartParser, FormParser)
    serializer_class = CSVUploadSerializer
    
    @extend_schema(
        summary="Upload Dots Labels CSV",
        description="Upload and process CSV file to update DotsLabel table. Required: category_name,label. Auto-creates categories if they don't exist.",
        request=CSVUploadSerializer,
        responses={
            200: {
                'type': 'object',
                'properties': {
                    'message': {'type': 'string'},
                    'results': {
                        'type': 'object',
                        'properties': {
                            'created': {'type': 'integer'},
                            'updated': {'type': 'integer'},
                            'errors': {'type': 'array', 'items': {'type': 'string'}},
                            'skipped': {'type': 'integer'}
                        }
                    }
                }
            },
            400: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string'},
                    'message': {'type': 'string'}
                }
            }
        }
    )
    @action(
        detail=False,
        methods=['POST'],
        parser_classes=[MultiPartParser, FormParser],
        url_path='upload-csv',
        url_name='upload-csv'
    )
    def upload_csv(self, request):
        serializer = CSVUploadSerializer(data=request.FILES)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        csv_file = serializer.validated_data['file']
        
        try:
            df = pd.read_csv(csv_file)
            
            # Validate required columns
            required_columns = ['category_name', 'label']
            missing_columns = [col for col in required_columns if col not in df.columns]
            if missing_columns:
                return Response(
                    {'error': f'Missing required columns: {missing_columns}'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            results = {
                'created': 0,
                'updated': 0,
                'errors': [],
                'skipped': 0
            }
            
            # Replace NaN with None for proper handling
            df = df.where(pd.notnull(df), None)
            
            with transaction.atomic():
                for index, row in df.iterrows():
                    try:
                        # Prepare data
                        category_name = str(row['category_name']).strip()
                        label_text = str(row['label']).strip()
                        
                        if not category_name or not label_text:
                            results['errors'].append(f"Row {index + 2}: Category name and label cannot be empty")
                            results['skipped'] += 1
                            continue
                        
                        # Get or create category
                        category, cat_created = DotsCategory.objects.get_or_create(
                            name=category_name
                        )
                        
                        # Check if label already exists across any category
                        existing_label = DotsLabel.objects.filter(
                            label__iexact=label_text
                        ).first()
                        
                        if existing_label:
                            results['errors'].append(
                                f"Row {index + 2}: Label '{label_text}' already exists in category "
                                f"'{existing_label.category.name}'. Labels must be unique across all categories."
                            )
                            results['skipped'] += 1
                            continue
                        
                        # Create new label if it doesn't exist
                        label_obj = DotsLabel.objects.create(
                            category=category,
                            label=label_text
                        )
                        results['created'] += 1
                            
                    except Exception as e:
                        results['errors'].append(f"Row {index + 2}: {str(e)}")
                        results['skipped'] += 1
            
            if results['errors']:
                return Response({
                    'message': 'Upload completed with errors',
                    'results': results
                }, status=status.HTTP_207_MULTI_STATUS)
            
            return Response({
                'message': 'Upload successful',
                'results': results
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            return Response({
                'error': f'Error processing file: {str(e)}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    @extend_schema(
        summary="Download Dots Labels as CSV",
        description="Download all dots labels data in CSV format",
        responses={
            200: OpenApiTypes.BINARY,
            400: OpenApiTypes.OBJECT,
        },
        methods=['GET']
    )
    @action(
        detail=False,
        methods=['GET'],
        url_path='download-csv',
        url_name='download-csv'
    )
    def download_csv(self, request):
        """Download all DotsLabel data as CSV"""
        response = HttpResponse(
            content_type='text/csv',
            headers={
                'Content-Disposition': 'attachment; filename="dots_labels.csv"'
            },
        )
        
        writer = csv.writer(response)
        
        # Write headers
        writer.writerow([
            'category_name',
            'label'
        ])
        
        # Get all labels with category relationships
        queryset = DotsLabel.objects.select_related('category').order_by('category__name', 'label')
        
        # Write data
        for label in queryset:
            writer.writerow([
                label.category.name,
                label.label
            ])
        
        return response
    
    @extend_schema(
        summary="Upload Legacy Dots CSV",
        description="Upload and process CSV file containing legacy dots feedback data. Creates users if they don't exist. Required columns: dot_id,giver,receiver,is_active,date,dot_type,attribute,comment",
        request=CSVUploadSerializer,
        responses={
            200: {
                'type': 'object',
                'properties': {
                    'message': {'type': 'string'},
                    'results': {
                        'type': 'object',
                        'properties': {
                            'dots_created': {'type': 'integer'},
                            'users_created': {'type': 'integer'},
                            'errors': {'type': 'array', 'items': {'type': 'string'}},
                            'skipped': {'type': 'integer'}
                        }
                    }
                }
            },
            400: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string'},
                    'message': {'type': 'string'}
                }
            }
        }
    )
    @action(
        detail=False,
        methods=['POST'],
        parser_classes=[MultiPartParser, FormParser],
        url_path='upload-legacy-dots-csv',
        url_name='upload-legacy-dots-csv'
    )
    def upload_legacy_dots_csv(self, request):
        serializer = CSVUploadSerializer(data=request.FILES)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        csv_file = serializer.validated_data['file']
        
        try:
            df = pd.read_csv(csv_file)
            
            # Validate required columns
            required_columns = ['dot_id', 'giver', 'receiver', 'is_active', 'date', 'dot_type', 'attribute', 'comment']
            missing_columns = [col for col in required_columns if col not in df.columns]
            if missing_columns:
                return Response(
                    {'error': f'Missing required columns: {missing_columns}'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            results = {
                'dots_created': 0,
                'users_created': 0,
                'errors': [],
                'skipped': 0
            }
            
            # Replace NaN with None for proper handling
            df = df.where(pd.notnull(df), None)
            
            # Group by dot_id to process each feedback entry as a batch
            # Remove duplicates caused by both "given" and "received" perspectives
            from collections import defaultdict
            dots_data = defaultdict(list)
            processed_combinations = set()  # Track unique detail combinations
            
            for index, row in df.iterrows():
                dot_id = row['dot_id']
                giver = str(row['giver']).strip()
                receiver = str(row['receiver']).strip() 
                attribute = str(row['attribute']).strip()
                dot_type = str(row['dot_type']).strip()
                
                # Create unique key to avoid processing same detail twice
                # Include dot_type to ensure complete uniqueness
                combination_key = (dot_id, giver, receiver, attribute, dot_type)
                
                # Skip if we've already processed this exact detail
                if combination_key in processed_combinations:
                    # logger.info(f"Skipping duplicate: dot_id={dot_id}, giver={giver}, receiver={receiver}, attribute={attribute}, dot_type={dot_type}")
                    continue
                    
                processed_combinations.add(combination_key)
                
                # Add row number (index + 2 because pandas is 0-indexed and we have header)
                row_data = row.to_dict()
                row_data['_row_number'] = index + 2
                dots_data[dot_id].append(row_data)
            
            logger.info(f"After deduplication: processing {len(dots_data)} unique dot_ids with {sum(len(rows) for rows in dots_data.values())} total details")
            
            with transaction.atomic():
                for dot_id, rows in dots_data.items():
                    try:
                        # Check if this dot already exists
                        if DotsGiven.objects.filter(legacy_dot_id=dot_id).exists():
                            results['skipped'] += 1
                            continue
                        
                        # Debug logging
                        logger.info(f"Processing dot_id {dot_id} with {len(rows)} detail rows")
                        
                        # Get the first row for common data
                        first_row = rows[0]
                        row_numbers = [str(row['_row_number']) for row in rows]
                        row_info = f"rows {','.join(row_numbers)}"
                        
                        # Get or create users directly from giver/receiver columns
                        giver = self._get_or_create_user_from_name(
                            first_row['giver'], 
                            str(first_row['is_active']).lower() == 'true',
                            results
                        )
                        receiver = self._get_or_create_user_from_name(
                            first_row['receiver'], 
                            True,  # receivers are always active
                            results
                        )
                        
                        # Debug logging
                        logger.info(f"Dot {dot_id} ({row_info}): giver='{first_row['giver']}' -> {giver.email if giver else None}, receiver='{first_row['receiver']}' -> {receiver.email if receiver else None}")
                        
                        if not receiver or not giver:
                            results['errors'].append(f"Dot {dot_id} ({row_info}): Could not create/find users")
                            results['skipped'] += 1
                            continue
                        
                        # Parse date
                        created_at = self._parse_legacy_date(first_row['date'])
                        if not created_at:
                            results['errors'].append(f"Dot {dot_id} ({row_info}): Invalid date format")
                            results['skipped'] += 1
                            continue
                        
                        # Create the main DotsGiven entry
                        dots_given = DotsGiven(
                            giver=giver,
                            receiver=receiver,
                            comment=str(first_row['comment']) if first_row['comment'] else '',
                            legacy_dot_id=dot_id
                        )
                        dots_given.save()
                        
                        # Update the created_at field to the legacy date (bypasses auto_now_add)
                        DotsGiven.objects.filter(id=dots_given.id).update(created_at=created_at)
                        
                        # Create DotsDetails for each attribute
                        for row in rows:
                            label = self._get_or_create_label(row['attribute'])
                            dot_type = self._get_or_create_dot_type(row['dot_type'])
                            
                            DotsDetails.objects.create(
                                dot=dots_given,
                                label=label,
                                dot_type=dot_type
                            )
                        
                        results['dots_created'] += 1
                        
                    except Exception as e:
                        row_info_for_error = f"rows {','.join([str(row.get('_row_number', '?')) for row in rows])}" if 'rows' in locals() else "unknown rows"
                        results['errors'].append(f"Dot {dot_id} ({row_info_for_error}): {str(e)}")
                        results['skipped'] += 1
            
            if results['errors']:
                return Response({
                    'message': 'Upload completed with errors',
                    'results': results
                }, status=status.HTTP_207_MULTI_STATUS)
            
            return Response({
                'message': 'Upload successful',
                'results': results
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            return Response({
                'error': f'Error processing file: {str(e)}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    @extend_schema(
        summary="Download Legacy Dots as CSV (Batched)",
        description="Download dots data in batches by user. Specify batch_size and batch_number to get specific user groups.",
        parameters=[
            OpenApiParameter(
                name='batch_size',
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                description='Number of users per batch (default: 5, max: 20)',
                required=False
            ),
            OpenApiParameter(
                name='batch_number',
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                description='Batch number to download (starts from 1)',
                required=False
            ),
            OpenApiParameter(
                name='user_type',
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description='Filter by user type: "giver" or "receiver" (default: "giver")',
                required=False
            )
        ],
        responses={
            200: OpenApiTypes.BINARY,
            400: OpenApiTypes.OBJECT,
        },
        methods=['GET']
    )
    @action(
        detail=False,
        methods=['GET'],
        url_path='download-legacy-dots-csv',
        url_name='download-legacy-dots-csv'
    )
    def download_legacy_dots_csv(self, request):
        """Download dots data in CSV format with batch support"""
        try:
            # Get query parameters
            batch_size = int(request.query_params.get('batch_size', 5))
            batch_number = int(request.query_params.get('batch_number', 1))
            user_type = request.query_params.get('user_type', 'giver')
            
            # Validate parameters
            if batch_size < 1 or batch_size > 20:
                return Response(
                    {'error': 'batch_size must be between 1 and 20'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            if batch_number < 1:
                return Response(
                    {'error': 'batch_number must be 1 or greater'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            if user_type not in ['giver', 'receiver']:
                return Response(
                    {'error': 'user_type must be "giver" or "receiver"'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Get users who have given dots (distinct givers)
            if user_type == 'giver':
                all_users = User.objects.filter(
                    dots_given_by__isnull=False
                ).distinct().order_by('email')
            else:  # receiver
                all_users = User.objects.filter(
                    dots_received_by__isnull=False
                ).distinct().order_by('email')
            
            total_users = all_users.count()
            total_batches = (total_users + batch_size - 1) // batch_size  # Ceiling division
            
            # Validate batch_number
            if batch_number > total_batches:
                return Response(
                    {
                        'error': f'batch_number {batch_number} exceeds total batches {total_batches}',
                        'total_users': total_users,
                        'total_batches': total_batches,
                        'batch_size': batch_size
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Get users for this batch
            start_index = (batch_number - 1) * batch_size
            end_index = start_index + batch_size
            batch_users = all_users[start_index:end_index]
            
            # Create response
            response = HttpResponse(content_type='text/csv')
            filename = f"legacy_dots_batch_{batch_number}_of_{total_batches}.csv"
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            
            # Add batch info headers
            response['X-Batch-Number'] = str(batch_number)
            response['X-Total-Batches'] = str(total_batches)
            response['X-Batch-Size'] = str(batch_size)
            response['X-Total-Users'] = str(total_users)
            response['X-Users-In-Batch'] = str(len(batch_users))
            
            writer = csv.writer(response)
            
            writer.writerow([
                'dot_id', 'giver', 'receiver', 'is_active', 
                'date', 'dot_type', 'attribute', 'comment'
            ])
            
            # Get dots for users in this batch
            if user_type == 'giver':
                dots = DotsGiven.objects.filter(
                    giver__in=batch_users
                ).select_related(
                    'giver', 'receiver'
                ).prefetch_related(
                    'details__label__category',
                    'details__dot_type'
                ).order_by('giver__email', 'created_at')
            else:  # receiver
                dots = DotsGiven.objects.filter(
                    receiver__in=batch_users
                ).select_related(
                    'giver', 'receiver'
                ).prefetch_related(
                    'details__label__category',
                    'details__dot_type'
                ).order_by('receiver__email', 'created_at')
            
            current_user = None
            dot_count = 0
            
            # Write data rows organized by user
            for dot in dots:
                target_user = dot.giver if user_type == 'giver' else dot.receiver
                
                # Get names
                giver_name = f"{dot.giver.first_name} {dot.giver.last_name}".strip()
                if not giver_name:
                    giver_name = dot.giver.email.split('@')[0]
                
                receiver_name = f"{dot.receiver.first_name} {dot.receiver.last_name}".strip()
                if not receiver_name:
                    receiver_name = dot.receiver.email.split('@')[0]
                
                # Add separator when user changes
                if current_user != target_user.email:
                    if current_user is not None:
                        writer.writerow(['', '', '', '', '', '', '', ''])
                    
                    current_user = target_user.email
                    target_name = f"{target_user.first_name} {target_user.last_name}".strip() or target_user.email.split('@')[0]
                    logger.info(f"Processing dots for {user_type}: {target_name}")
                
                # Format date
                date_str = dot.created_at.strftime('%Y-%m-%dT%H:%M:%S')
                
                # Write one row per detail
                for detail in dot.details.all():
                    writer.writerow([
                        dot.legacy_dot_id or '',
                        giver_name,
                        receiver_name,
                        'TRUE' if dot.giver.is_active and dot.receiver.is_active else 'FALSE',
                        date_str,
                        detail.dot_type.type,
                        detail.label.label,
                        dot.comment or ''
                    ])
                    dot_count += 1
            writer.writerow([
                f'# Batch {batch_number} of {total_batches} | Users: {len(batch_users)} | Total Users: {total_users}'
            ])
            
            logger.info(
                f"Batch {batch_number}/{total_batches} downloaded: "
                f"{len(batch_users)} users, {dot_count} dot details"
            )
            
            return response
            
        except ValueError as e:
            return Response(
                {'error': 'Invalid parameter format', 'message': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as e:
            logger.error(f"Error downloading legacy dots CSV: {str(e)}", exc_info=True)
            return Response(
                {'error': 'Failed to generate CSV file', 'message': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    def _get_or_create_user_from_name(self, name, is_active, results):
        """Get or create user from name with lexaeon.com email format"""
        if not name or pd.isna(name):
            return None
            
        name = str(name).strip()
        if not name:
            return None
            
        # Generate email with first name only
        name_parts = name.split()
        if not name_parts:
            return None
            
        first_name = name_parts[0].lower()
        email = f"{first_name}@lexaeon.com"
        
        # Try to find existing user by email first
        try:
            return User.objects.get(email=email)
        except User.DoesNotExist:
            pass
        
        # Try to find by first name (case insensitive) with full name match
        try:
            users_with_same_first_name = User.objects.filter(first_name__iexact=name_parts[0])
            for user in users_with_same_first_name:
                user_full_name = f"{user.first_name} {user.last_name}".strip()
                if user_full_name.lower() == name.lower():
                    return user
            # No exact match found by name, continue to create new user
        except User.DoesNotExist:
            pass
        
        # Create new user with default password
        user_data = {
            'email': email,
            'first_name': name_parts[0],
            'is_active': is_active,
            'role': 'team_member',
            'password': 'TempPass123!'  # Default password for all imported users
        }
        
        if len(name_parts) > 1:
            user_data['last_name'] = ' '.join(name_parts[1:])
        
        user = User.objects.create_user(**user_data)
        results['users_created'] += 1
        
        return user

    def _parse_legacy_date(self, date_string):
        """Parse date string in ISO format '2025-10-10T20:53:00' to datetime object"""
        from datetime import datetime

        from django.utils import timezone
        
        try:
            if not date_string or pd.isna(date_string):
                return timezone.now()
            
            date_string = str(date_string).strip()
            
            # Parse ISO format: '2025-10-10T20:53:00'
            if 'T' in date_string:
                # ISO format with time
                dt = datetime.fromisoformat(date_string)
            else:
                # Fallback: try to parse as date only
                dt = datetime.fromisoformat(date_string + 'T00:00:00')
            
            # Make it timezone aware
            return timezone.make_aware(dt, timezone.get_current_timezone())
        except (ValueError, AttributeError) as e:
            logger.warning(f"Could not parse date '{date_string}': {e}")
            return timezone.now()

    def _get_or_create_label(self, attribute):
        """Get existing label for the attribute - throw error if not found"""
        if not attribute or pd.isna(attribute):
            raise ValueError("Attribute cannot be empty")
        
        attribute = str(attribute).strip()
        
        # Normalize smart quotes to straight quotes using Unicode code points
        normalized_attribute = attribute
        
        # Replace left/right smart double quotes with straight double quotes
        normalized_attribute = normalized_attribute.replace('\u201c', '"')  # Left double quotation mark
        normalized_attribute = normalized_attribute.replace('\u201d', '"')  # Right double quotation mark
        
        # Replace left/right smart single quotes with straight single quotes
        normalized_attribute = normalized_attribute.replace('\u2018', "'")  # Left single quotation mark
        normalized_attribute = normalized_attribute.replace('\u2019', "'")  # Right single quotation mark
        
        # Normalize whitespace
        normalized_attribute = ' '.join(normalized_attribute.split())
        
        # Try to find label by normalizing BOTH the search term AND database labels
        all_labels = DotsLabel.objects.all()
        
        for label_obj in all_labels:
            # Normalize the database label the same way
            normalized_db_label = label_obj.label
            normalized_db_label = normalized_db_label.replace('\u201c', '"')
            normalized_db_label = normalized_db_label.replace('\u201d', '"')
            normalized_db_label = normalized_db_label.replace('\u2018', "'")
            normalized_db_label = normalized_db_label.replace('\u2019', "'")
            normalized_db_label = ' '.join(normalized_db_label.split())
            
            # Case-insensitive comparison of normalized versions
            if normalized_db_label.lower() == normalized_attribute.lower():
                return label_obj
        
        # NOT FOUND - Log error details
        logger.error(f"❌ Label NOT FOUND")
        logger.error(f"  Original attribute: '{attribute}'")
        logger.error(f"  Normalized attribute: '{normalized_attribute}'")
        
        raise ValueError(f"Label '{normalized_attribute}' not found in any category. Please create this label first before importing data.")

    def _get_or_create_dot_type(self, dot_type):
        """Get or create dot type"""
        if not dot_type or pd.isna(dot_type):
            dot_type = "thumbs_up"  # default
        
        dot_type = str(dot_type).strip()
        
        # Map variations to standard types
        dot_type_mapping = {
            'thumbs_up': 'thumbs_up',
            'ok': 'ok',
            'okay': 'ok', 
            'loop': 'loop'
        }
        
        standard_type = dot_type_mapping.get(dot_type.lower(), 'thumbs_up')
        
        dot_type_obj, created = DotType.objects.get_or_create(
            type=standard_type
        )
        
        return dot_type_obj

class UserDotsSummaryView(APIView):
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        summary="Get comprehensive dots summary with sentiment breakdown",
        description="Returns complete dots activity summary for specified user including dot type breakdowns (thumbs_up, okay, loop)",
        responses={
            200: DotsSummaryResponseSerializer,
            404: OpenApiResponse(description="User not found")
        }
    )
    def get(self, request, user_id):
        requesting_user = request.user.email
        performance_logger.info(f"UserDotsSummaryView requested by {requesting_user} for user_id {user_id}")
        
        # Get the target user
        try:
            user = User.objects.get(id=user_id, is_active=True)
        except User.DoesNotExist:
            performance_logger.warning(f"UserDotsSummaryView: User {user_id} not found (requested by {requesting_user})")
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)
        
        # 1. Basic stats with single query
        basic_stats = DotsDetails.objects.filter(
            models.Q(dot__giver=user) | models.Q(dot__receiver=user)
        ).exclude(
            dot__dot_quality='bad'  # Exclude bad dots from all counts
        ).aggregate(
            total_given=Count('id', filter=models.Q(dot__giver=user)),
            total_received=Count('id', filter=models.Q(dot__receiver=user)),
            given_thumbs_up=Count('id', filter=models.Q(dot__giver=user, dot_type__type='thumbs_up')),
            given_ok=Count('id', filter=models.Q(dot__giver=user, dot_type__type='ok')),
            given_loop=Count('id', filter=models.Q(dot__giver=user, dot_type__type='loop')),
            received_thumbs_up=Count('id', filter=models.Q(dot__receiver=user, dot_type__type='thumbs_up')),
            received_ok=Count('id', filter=models.Q(dot__receiver=user, dot_type__type='ok')),
            received_loop=Count('id', filter=models.Q(dot__receiver=user, dot_type__type='loop'))
        )
                
        # 2. Last activity dates with single query
        activity_stats = DotsGiven.objects.filter(
            models.Q(giver=user) | models.Q(receiver=user)
        ).exclude(
            dot_quality='bad'
        ).aggregate(
            last_given=Max('created_at', filter=models.Q(giver=user)),
            last_received=Max('created_at', filter=models.Q(receiver=user))
        )
        
        # 3. Top givers with single query
        top_givers_data = DotsDetails.objects.filter(
            dot__receiver=user,
            dot__giver__is_active=True
        ).select_related(
            'dot__giver'
        ).exclude(
            dot__dot_quality='bad'
        ).values(
            'dot__giver__id', 'dot__giver__email', 'dot__giver__first_name',
            'dot__giver__last_name', 'dot__giver__is_active'
        ).annotate(
            total_dots=Count('id'),
            thumbs_up_count=Count('id', filter=models.Q(dot_type__type='thumbs_up')),
            ok_count=Count('id', filter=models.Q(dot_type__type='ok')),
            loop_count=Count('id', filter=models.Q(dot_type__type='loop'))
        ).order_by('-total_dots')[:3]
        
        # Format top givers to match expected structure
        top_givers = []
        for giver in top_givers_data:
            top_givers.append({
                'id': giver['dot__giver__id'],
                'email': giver['dot__giver__email'],
                'is_active': giver['dot__giver__is_active'],
                'first_name': giver['dot__giver__first_name'],
                'last_name': giver['dot__giver__last_name'],
                'thumbs_up_count': giver['thumbs_up_count'],
                'ok_count': giver['ok_count'],
                'loop_count': giver['loop_count'],
                'total_dots': giver['total_dots'],
                'full_name': f"{giver['dot__giver__first_name']} {giver['dot__giver__last_name']}".strip() or giver['dot__giver__email'].split('@')[0]
            })
        
        # 4. Top receivers with single query
        top_receivers_data = DotsDetails.objects.filter(
            dot__giver=user,
            dot__receiver__is_active=True
        ).select_related(
            'dot__receiver'
        ).exclude(
            dot__dot_quality='bad'
        ).values(
            'dot__receiver__id', 'dot__receiver__email', 'dot__receiver__first_name',
            'dot__receiver__last_name', 'dot__receiver__is_active'
        ).annotate(
            total_dots=Count('id'),
            thumbs_up_count=Count('id', filter=models.Q(dot_type__type='thumbs_up')),
            ok_count=Count('id', filter=models.Q(dot_type__type='ok')),
            loop_count=Count('id', filter=models.Q(dot_type__type='loop'))
        ).order_by('-total_dots')[:3]
        
        # Format top receivers to match expected structure
        top_receivers = []
        for receiver in top_receivers_data:
            top_receivers.append({
                'id': receiver['dot__receiver__id'],
                'email': receiver['dot__receiver__email'],
                'is_active': receiver['dot__receiver__is_active'],
                'first_name': receiver['dot__receiver__first_name'],
                'last_name': receiver['dot__receiver__last_name'],
                'thumbs_up_count': receiver['thumbs_up_count'],
                'ok_count': receiver['ok_count'],
                'loop_count': receiver['loop_count'],
                'total_dots': receiver['total_dots'],
                'full_name': f"{receiver['dot__receiver__first_name']} {receiver['dot__receiver__last_name']}".strip() or receiver['dot__receiver__email'].split('@')[0]
            })
        
        # 5. Top attributes received
        top_received_attrs = DotsDetails.objects.filter(
            dot__receiver=user
        ).select_related(
            'label__category'
        ).exclude(
            dot__dot_quality = 'bad'
        ).values(
            'label__label', 'label__category__name'
        ).annotate(
            total_count=Count('id'),
            thumbs_up_count=Count('id', filter=models.Q(dot_type__type='thumbs_up')),
            ok_count=Count('id', filter=models.Q(dot_type__type='ok')),
            loop_count=Count('id', filter=models.Q(dot_type__type='loop'))
        ).order_by('-total_count')[:10]
        
        # 6. Top attributes given
        top_given_attrs = DotsDetails.objects.filter(
            dot__giver=user
        ).select_related(
            'label__category'
        ).exclude(
            dot__dot_quality = 'bad'
        ).values(
            'label__label', 'label__category__name'
        ).annotate(
            total_count=Count('id'),
            thumbs_up_count=Count('id', filter=models.Q(dot_type__type='thumbs_up')),
            ok_count=Count('id', filter=models.Q(dot_type__type='ok')),
            loop_count=Count('id', filter=models.Q(dot_type__type='loop'))
        ).order_by('-total_count')[:10]
        
        # Calculate totals from aggregated data
        total_given = basic_stats['total_given']
        total_received = basic_stats['total_received']
        # Note: User model uses dynamic count properties, no cached fields to update
        
        # Prepare response
        response_data = {
            'total_dots_given': total_given,
            'total_dots_received': total_received,
            'dots_given_by_type': {
                'thumbs_up': basic_stats['given_thumbs_up'],
                'ok': basic_stats['given_ok'],
                'loop': basic_stats['given_loop']
            },
            'dots_received_by_type': {
                'thumbs_up': basic_stats['received_thumbs_up'],
                'ok': basic_stats['received_ok'],
                'loop': basic_stats['received_loop']
            },
            'last_dot_given': activity_stats['last_given'],
            'last_dot_received': activity_stats['last_received'],
            'most_dots_received_from': top_givers,
            'most_dots_given_to': top_receivers,
            'top_attributes_received': [
                {
                    'label_text': attr['label__label'],
                    'category_name': attr['label__category__name'],
                    'total_count': attr['total_count'],
                    'thumbs_up_count': attr['thumbs_up_count'],
                    'ok_count': attr['ok_count'],
                    'loop_count': attr['loop_count']
                } for attr in top_received_attrs
            ],
            'top_attributes_given': [
                {
                    'label_text': attr['label__label'],
                    'category_name': attr['label__category__name'],
                    'total_count': attr['total_count'],
                    'thumbs_up_count': attr['thumbs_up_count'],
                    'ok_count': attr['ok_count'],
                    'loop_count': attr['loop_count']
                } for attr in top_given_attrs
            ]
        }
        
        return Response(response_data)

class UserDotsReceivedDetailsView(APIView):
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        summary="Get dots received transaction details",
        description="Returns detailed list of dots received by the user",
        responses={200: DotsTransactionDetailSerializer(many=True)},
    )
    def get(self, request, user_id):
        try:
            user = User.objects.get(id=user_id, is_active=True)
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)
        
        # Get all dots received
        dots_received = DotsGiven.objects.filter(
            receiver=user
        ).select_related('giver', 'receiver').prefetch_related(
            'details__label__category', 'details__dot_type'
        ).exclude(
            dot_quality='bad'
        ).order_by('-created_at')
        
        serializer = DotsTransactionDetailSerializer(dots_received, many=True)
        return Response(serializer.data)
    
class UserDotsReceivedDetailsPaginatedView(APIView):
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        summary="Get paginated dots received transaction details",
        description="Returns paginated list of dots received by the user with navigation links",
        parameters=[
            OpenApiParameter(
                name='page',
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                description='Page number (default: 1)',
                required=False
            ),
            OpenApiParameter(
                name='page_size',
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                description='Number of items per page (default: 20, max: 100)',
                required=False
            )
        ],
        responses={
            200: OpenApiResponse(
                description="Paginated dots received data",
                examples=[
                    OpenApiExample(
                        'Paginated Response',
                        value={
                            "count": 127,
                            "next": "http://localhost:8000/api/dots/users/5/received/paginated/?page=2",
                            "previous": None,
                            "total_pages": 7,
                            "current_page": 1,
                            "page_size": 20,
                            "results": ["... dots data ..."]
                        }
                    )
                ]
            )
        }
    )
    def get(self, request, user_id):
        page = request.GET.get('page', 1)
        page_size = request.GET.get('page_size', 20)
        performance_logger.info(f"Paginated dots received requested by {request.user.email} for user_id {user_id} (page={page}, size={page_size})")
        
        try:
            user = User.objects.get(id=user_id, is_active=True)
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)
        
        # Get all dots received
        dots_received = DotsGiven.objects.filter(
            receiver=user
        ).select_related('giver', 'receiver').prefetch_related(
            'details__label__category', 'details__dot_type'
        ).exclude(
            dot_quality='bad'
        ).order_by('-created_at')
        
        paginator = StandardResultsSetPagination()
        paginated_dots = paginator.paginate_queryset(dots_received, request)
        if paginated_dots is not None:
            serializer = DotsTransactionDetailSerializer(paginated_dots, many=True)
            return paginator.get_paginated_response(serializer.data)
        
        serializer = DotsTransactionDetailSerializer(dots_received, many=True)
        return Response(serializer.data)

class UserDotsGivenDetailsView(APIView):
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        summary="Get dots given transaction details", 
        description="Returns detailed list of dots given by the user",
        responses={200: DotsTransactionDetailSerializer(many=True)},
    )
    def get(self, request, user_id):
        try:
            user = User.objects.get(id=user_id, is_active=True)
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)
        
        # Get all dots given
        dots_given = DotsGiven.objects.filter(
            giver=user
        ).select_related('giver', 'receiver').prefetch_related(
            'details__label__category', 'details__dot_type'
        ).order_by('-created_at')
        
        serializer = DotsTransactionDetailSerializer(dots_given, many=True)
        return Response(serializer.data)

class UserDotsGivenDetailsPaginatedView(APIView):
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        summary="Get paginated dots given transaction details", 
        description="Returns paginated list of dots given by the user with navigation links",
        parameters=[
            OpenApiParameter(
                name='page',
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                description='Page number (default: 1)',
                required=False
            ),
            OpenApiParameter(
                name='page_size',
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                description='Number of items per page (default: 20, max: 100)',
                required=False
            )
        ],
        responses={
            200: OpenApiResponse(
                description="Paginated dots given data",
                examples=[
                    OpenApiExample(
                        'Paginated Response',
                        value={
                            "count": 82,
                            "next": "http://localhost:8000/api/dots/users/5/given/paginated/?page=2",
                            "previous": None,
                            "total_pages": 5,
                            "current_page": 1,
                            "page_size": 20,
                            "results": ["... dots data ..."]
                        }
                    )
                ]
            )
        }
    )
    def get(self, request, user_id):
        try:
            user = User.objects.get(id=user_id, is_active=True)
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)
        
        # Get all dots given
        dots_given = DotsGiven.objects.filter(
            giver=user
        ).select_related('giver', 'receiver').prefetch_related(
            'details__label__category', 'details__dot_type'
        ).order_by('-created_at')
        
        paginator = StandardResultsSetPagination()
        page = paginator.paginate_queryset(dots_given, request)
        if page is not None:
            serializer = DotsTransactionDetailSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)
        
        serializer = DotsTransactionDetailSerializer(dots_given, many=True)
        return Response(serializer.data)

class DotsCategoryCreateView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]
    
    @extend_schema(
        summary="Create a new dots category",
        description="Create a new category for organizing dots labels. Only admin users can create categories.",
        request=DotsCategorySerializer,
        responses={
            201: DotsCategorySerializer,
            400: OpenApiResponse(description="Validation errors"),
            401: OpenApiResponse(description="Authentication required"),
            403: OpenApiResponse(description="Admin access required")
        },
        examples=[
            OpenApiExample(
                'Create category request',
                value={
                    "name": "Leadership"
                },
                request_only=True
            ),
            OpenApiExample(
                'Create category response',
                value={
                    "id": 5,
                    "name": "Leadership"
                },
                response_only=True
            )
        ]
    )
    def post(self, request):
        # Create category
        serializer = DotsCategorySerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        
        # Check for duplicate category name error
        if 'name' in serializer.errors:
            for error in serializer.errors['name']:
                if 'already exists' in str(error):
                    return Response({
                        'error': 'A category with this name already exists.'
                    }, status=status.HTTP_400_BAD_REQUEST)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class DotsCategoryDetailView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]
    
    @extend_schema(
        summary="Update an existing dots category",
        description="Update the name of an existing dots category. Only admin users can update categories.",
        request=DotsCategorySerializer,
        responses={
            200: DotsCategorySerializer,
            400: OpenApiResponse(description="Validation errors"),
            401: OpenApiResponse(description="Authentication required"),
            403: OpenApiResponse(description="Admin access required"),
            404: OpenApiResponse(description="Category not found")
        },
        examples=[
            OpenApiExample(
                'Update category request',
                value={
                    "name": "Leadership & Management"
                },
                request_only=True
            ),
            OpenApiExample(
                'Update category response',
                value={
                    "id": 5,
                    "name": "Leadership & Management"
                },
                response_only=True
            )
        ]
    )
    def patch(self, request, pk):
        # Update category
        try:
            category = DotsCategory.objects.get(pk=pk)
        except DotsCategory.DoesNotExist:
            return Response({'error': 'Category not found'}, status=status.HTTP_404_NOT_FOUND)
        
        serializer = DotsCategorySerializer(category, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        
        # Check for duplicate category name error
        if 'name' in serializer.errors:
            for error in serializer.errors['name']:
                if 'already exists' in str(error):
                    return Response({
                        'error': 'A category with this name already exists.'
                    }, status=status.HTTP_400_BAD_REQUEST)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @extend_schema(
        summary="Delete a dots category",
        description="Delete an existing dots category and all its associated labels. Only admin users can delete categories.",
        responses={
            204: OpenApiResponse(description="Category deleted successfully"),
            401: OpenApiResponse(description="Authentication required"),
            403: OpenApiResponse(description="Admin access required"),
            404: OpenApiResponse(description="Category not found")
        }
    )
    def delete(self, request, pk):
        # Delete category
        try:
            category = DotsCategory.objects.get(pk=pk)
            category.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except DotsCategory.DoesNotExist:
            return Response({'error': 'Category not found'}, status=status.HTTP_404_NOT_FOUND)


class DotsLabelCreateView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]
    
    @extend_schema(
        summary="Create a new dots label",
        description="Create a new label within a specific category. Only admin users can create labels.",
        request=DotsLabelSerializer,
        responses={
            201: DotsLabelSerializer,
            400: OpenApiResponse(description="Validation errors"),
            401: OpenApiResponse(description="Authentication required"),
            403: OpenApiResponse(description="Admin access required")
        },
        examples=[
            OpenApiExample(
                'Create label request',
                value={
                    "category": 1,
                    "label": "Showed great initiative"
                },
                request_only=True
            ),
            OpenApiExample(
                'Create label response',
                value={
                    "id": 15,
                    "category": 1,
                    "label": "Showed great initiative"
                },
                response_only=True
            )
        ]
    )
    def post(self, request):
        # Create label
        serializer = DotsLabelSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        
        # Check for duplicate label error
        if 'non_field_errors' in serializer.errors:
            for error in serializer.errors['non_field_errors']:
                if 'already exists' in str(error):
                    return Response({
                        'error': str(error)
                    }, status=status.HTTP_400_BAD_REQUEST)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class DotsLabelDetailView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]
    
    @extend_schema(
        summary="Update an existing dots label",
        description="Update the text or category of an existing dots label. Only admin users can update labels.",
        request=DotsLabelSerializer,
        responses={
            200: DotsLabelSerializer,
            400: OpenApiResponse(description="Validation errors"),
            401: OpenApiResponse(description="Authentication required"),
            403: OpenApiResponse(description="Admin access required"),
            404: OpenApiResponse(description="Label not found")
        },
        examples=[
            OpenApiExample(
                'Update label request',
                value={
                    "category": 2,
                    "label": "Demonstrated exceptional initiative"
                },
                request_only=True
            ),
            OpenApiExample(
                'Update label response',
                value={
                    "id": 15,
                    "category": 2,
                    "label": "Demonstrated exceptional initiative"
                },
                response_only=True
            )
        ]
    )
    def patch(self, request, pk):
        # Update label
        try:
            label = DotsLabel.objects.get(pk=pk)
        except DotsLabel.DoesNotExist:
            return Response({'error': 'Label not found'}, status=status.HTTP_404_NOT_FOUND)
        
        serializer = DotsLabelSerializer(label, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        
        # Check for duplicate label error
        if 'non_field_errors' in serializer.errors:
            for error in serializer.errors['non_field_errors']:
                if 'already exists' in str(error):
                    return Response({
                        'error': str(error)
                    }, status=status.HTTP_400_BAD_REQUEST)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @extend_schema(
        summary="Delete a dots label",
        description="Delete an existing dots label. Only admin users can delete labels. Note: This may affect existing dots that reference this label.",
        responses={
            204: OpenApiResponse(description="Label deleted successfully"),
            401: OpenApiResponse(description="Authentication required"),
            403: OpenApiResponse(description="Admin access required"),
            404: OpenApiResponse(description="Label not found")
        }
    )
    def delete(self, request, pk):
        # Delete label
        try:
            label = DotsLabel.objects.get(pk=pk)
            label.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except DotsLabel.DoesNotExist:
            return Response({'error': 'Label not found'}, status=status.HTTP_404_NOT_FOUND)
        
class AdminDashboardView(APIView):
    """
    Single endpoint that returns all dashboard data in the format expected by frontend
    """
    permission_classes = [IsAuthenticated, IsBusinessAdmin]
    
    def get(self, request):
        try:
            data = {
                'activity': self._get_activity_overview(),
                'monthlyActivity': self._get_monthly_activity(),
                'feedbackType': self._get_feedback_types(),
            }
            
            return Response(data, status=status.HTTP_200_OK)
        
        except Exception as e:
            return Response(
                {'error': f'Error fetching dashboard data: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    def _get_activity_overview(self):
        """
        Get employees who haven't given dots and who gave dots recently
        Returns format matching: { not_giving_dots: [], giving_dots: [] }
        """
        active_users = User.objects.filter(
            is_active=True,
            role__in=['team_member', 'manager']
        ).annotate(
            real_last_dots_given=Max('dots_given_by__created_at')
        )
        
        # Top 5 employees who haven't given dots in the longest time
        longest_inactive = active_users.annotate(
            last_activity=Coalesce('real_last_dots_given', 'date_joined')
        ).order_by('last_activity')[:5]
        
        # Top 5 employees who gave dots most recently
        most_recent = active_users.filter(
            real_last_dots_given__isnull=False
        ).order_by('-real_last_dots_given')[:5]
        
        # Format data
        not_giving_dots = []
        for user in longest_inactive:
            days = None
            reference_date = user.real_last_dots_given or user.date_joined
            
            if reference_date:
                delta = timezone.now() - reference_date
                days = delta.days
            
            not_giving_dots.append({
                'user_id': user.id,
                'first_name': user.first_name or '',
                'last_name': user.last_name or '',
                'days': days
            })
        
        giving_dots = []
        for user in most_recent:
            days = None
            if user.real_last_dots_given:
                delta = timezone.now() - user.real_last_dots_given
                days = delta.days
            
            giving_dots.append({
                'user_id': user.id,
                'first_name': user.first_name or '',
                'last_name': user.last_name or '',
                'days': days
            })
        
        return {
            'not_giving_dots': not_giving_dots,
            'giving_dots': giving_dots
        }
    
    def _get_monthly_activity(self):
        """
        Get employees with fewest and most dots per month (average over actual active period)
        Returns format matching: { fewerDotGivers: [], mostDotGivers: [] }
        
        FIX #1: Calculate actual months active instead of fixed 12 months
        FIX #3: Use single annotated query instead of N+1 queries
        """
        one_year_ago = timezone.now() - timedelta(days=365)
        now = timezone.now()
        
        # Single query with annotation - FIXES N+1 PROBLEM
        active_users = User.objects.filter(
            is_active=True,
            role__in=['team_member', 'manager']
        ).annotate(
            total_dots_year=Count(
                'dots_given_by__details',
                filter=models.Q(dots_given_by__created_at__gte=one_year_ago)
            )
        )
        
        user_stats = []
        for user in active_users:
            # Calculate actual months active - FIXES DIVISOR PROBLEM
            # Start date is the later of: one_year_ago or user.date_joined
            start_date = max(user.date_joined, one_year_ago) if user.date_joined else one_year_ago
            
            # Calculate months between start_date and now
            months_active = relativedelta(now, start_date).months + \
                          (relativedelta(now, start_date).years * 12)
            
            # Ensure at least 1 month to avoid division by zero
            months_active = max(months_active, 1)
            
            # Use the already-annotated total_dots_year
            total_dots = user.total_dots_year
            
            # Calculate average per month based on actual active time
            avg_per_month = total_dots / months_active if months_active > 0 else 0
            
            user_stats.append({
                'user_id': user.id,
                'first_name': user.first_name or '',
                'last_name': user.last_name or '',
                'dots_given': math.ceil(avg_per_month),
                'total_dots': total_dots,
                'months_active': months_active  # For debugging if needed
            })
        
        # Sort for fewest and most
        fewest_givers = sorted(user_stats, key=lambda x: x['dots_given'])[:5]
        most_givers = sorted(user_stats, key=lambda x: x['dots_given'], reverse=True)[:5]
        
        # Format to match frontend expectations
        fewerDotGivers = [{
            'user_id': stat['user_id'],
            'first_name': stat['first_name'],
            'last_name': stat['last_name'],
            'dots_given': stat['dots_given']
        } for stat in fewest_givers]
        
        mostDotGivers = [{
            'user_id': stat['user_id'],
            'first_name': stat['first_name'],
            'last_name': stat['last_name'],
            'dots_given': stat['dots_given']
        } for stat in most_givers]
        
        return {
            'fewerDotGivers': fewerDotGivers,
            'mostDotGivers': mostDotGivers
        }
    
    def _get_feedback_types(self):
        """
        Get top 5 thumbs_up givers and top 5 loop givers with percentage breakdown
        Returns format: { thumbs_up: [], loop: [] }
        
        FIX #2: Handle negative diff when percentages sum to >100
        """
        try:
            thumbs_up_type = DotType.objects.get(type='thumbs_up')
            loop_type = DotType.objects.get(type='loop')
            ok_type = DotType.objects.get(type='ok')
        except DotType.DoesNotExist:
            return {
                'thumbs_up': [],
                'loop': []
            }
        
        active_users = User.objects.filter(
            is_active=True,
            role__in=['team_member', 'manager']
        )
        
        # Annotate users with counts for each type
        users_with_stats = active_users.annotate(
            thumbs_up_count=Count(
                'dots_given_by__details',
                filter=models.Q(dots_given_by__details__dot_type=thumbs_up_type) & ~models.Q(dots_given_by__dot_quality='bad')
            ),
            loop_count=Count(
                'dots_given_by__details',
                filter=models.Q(dots_given_by__details__dot_type=loop_type) & ~models.Q(dots_given_by__dot_quality='bad')
            ),
            ok_count=Count(
                'dots_given_by__details',
                filter=models.Q(dots_given_by__details__dot_type=ok_type) & ~models.Q(dots_given_by__dot_quality='bad')
            ),
            total_dots=Count(
                'dots_given_by__details',
                filter=~models.Q(dots_given_by__dot_quality='bad')
            )
        ).filter(total_dots__gt=0).annotate(
            thumbs_up_pct=Case(
                When(total_dots__gt=0, then=ExpressionWrapper(
                    F('thumbs_up_count') * 100.0 / F('total_dots'),
                    output_field=FloatField()
                )),
                default=0.0,
                output_field=FloatField()
            ),
            loop_pct=Case(
                When(total_dots__gt=0, then=ExpressionWrapper(
                    F('loop_count') * 100.0 / F('total_dots'),
                    output_field=FloatField()
                )),
                default=0.0,
                output_field=FloatField()
            )
        )
        
        # Top 5 thumbs up givers
        top_thumbs_up = users_with_stats.order_by('-thumbs_up_pct', '-total_dots')[:5]
        
        # Top 5 loop givers
        top_loop = users_with_stats.order_by('-loop_pct', '-total_dots')[:5]
        
        # Format data with percentage breakdown - FIXED ROUNDING
        def format_feedback_data(users):
            result = []
            for user in users:
                thumbs_up_count = user.thumbs_up_count
                loop_count = user.loop_count
                ok_count = user.ok_count
                total = user.total_dots
                
                if total > 0:
                    # Calculate raw percentages
                    raw_thumbs = (thumbs_up_count / total) * 100
                    raw_loop = (loop_count / total) * 100
                    raw_ok = (ok_count / total) * 100
                    
                    # Get integer parts (floor)
                    thumbs_int = int(raw_thumbs)
                    loop_int = int(raw_loop)
                    ok_int = int(raw_ok)
                    
                    # Calculate remainders
                    thumbs_rem = raw_thumbs - thumbs_int
                    loop_rem = raw_loop - loop_int
                    ok_rem = raw_ok - ok_int
                    
                    # Calculate sum and difference from 100
                    current_sum = thumbs_int + loop_int + ok_int
                    diff = 100 - current_sum
                    
                    # Create list of (type, remainder) for adjustment
                    remainders = [
                        ('thumbs', thumbs_rem),
                        ('loop', loop_rem),
                        ('ok', ok_rem)
                    ]
                    # Sort by remainder descending (largest first)
                    remainders.sort(key=lambda x: x[1], reverse=True)
                    
                    # Initialize percentages
                    adjustments = {'thumbs': thumbs_int, 'loop': loop_int, 'ok': ok_int}
                    
                    # FIXED: Handle both positive and negative diff
                    if diff > 0:
                        # Need to add - distribute to largest remainders
                        for i in range(diff):
                            key = remainders[i][0]
                            adjustments[key] += 1
                    elif diff < 0:
                        # Need to subtract - take from largest remainders
                        for i in range(abs(diff)):
                            key = remainders[i][0]
                            adjustments[key] -= 1
                    # If diff == 0, no adjustment needed
                    
                    thumbs_up_percentage = adjustments['thumbs']
                    loop_percentage = adjustments['loop']
                    ok_percentage = adjustments['ok']
                    
                    # Safety check: ensure sum is exactly 100
                    assert thumbs_up_percentage + loop_percentage + ok_percentage == 100, \
                        f"Percentages don't sum to 100: {thumbs_up_percentage} + {loop_percentage} + {ok_percentage} = {thumbs_up_percentage + loop_percentage + ok_percentage}"
                else:
                    thumbs_up_percentage = 0
                    loop_percentage = 0
                    ok_percentage = 0
                
                result.append({
                    'user_id': user.id,
                    'first_name': user.first_name or '',
                    'last_name': user.last_name or '',
                    'thumbs_up_percentage': thumbs_up_percentage,
                    'loop_percentage': loop_percentage,
                    'ok_percentage': ok_percentage,
                    'total_dots': total
                })
            return result
        
        return {
            'thumbs_up': format_feedback_data(top_thumbs_up),
            'loop': format_feedback_data(top_loop)
        }

class AdminDashboardReceivedView(APIView):
    """
    Single endpoint that returns all dashboard data for received dots
    """
    permission_classes = [IsAuthenticated, IsBusinessAdmin]
    
    def get(self, request):
        try:
            data = {
                'activity': self._get_activity_overview(),
                'monthlyActivity': self._get_monthly_activity(),
                'feedbackType': self._get_feedback_types(),
            }
            
            return Response(data, status=status.HTTP_200_OK)
        
        except Exception as e:
            return Response(
                {'error': f'Error fetching dashboard data: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def _get_activity_overview(self):
        """
        Get employees who haven't received dots and who received dots recently
        Returns format matching: { not_receiving_dots: [], receiving_dots: [] }
        """
        active_users = User.objects.filter(
            is_active=True,
            role__in=['team_member', 'manager']
        ).annotate(
            last_dots_received=Max('dots_received_by__created_at')
        )
        
        # Top 5 employees who haven't received dots in the longest time
        # We use Coalesce to treat 'never received' (NULL) as 'date_joined'
        longest_inactive = active_users.annotate(
            last_activity=Coalesce('last_dots_received', 'date_joined')
        ).order_by('last_activity')[:5]
        
        # Top 5 employees who received dots most recently
        most_recent = active_users.filter(
            last_dots_received__isnull=False
        ).order_by('-last_dots_received')[:5]
        
        # Format data
        not_receiving_dots = []
        for user in longest_inactive:
            days = None
            reference_date = user.last_dots_received or user.date_joined
            
            if reference_date:
                delta = timezone.now() - reference_date
                days = delta.days
            
            not_receiving_dots.append({
                'user_id': user.id,
                'first_name': user.first_name or '',
                'last_name': user.last_name or '',
                'days': days
            })
        
        receiving_dots = []
        for user in most_recent:
            days = None
            if user.last_dots_received:
                delta = timezone.now() - user.last_dots_received
                days = delta.days
            
            receiving_dots.append({
                'user_id': user.id,
                'first_name': user.first_name or '',
                'last_name': user.last_name or '',
                'days': days
            })
        
        return {
            'not_receiving_dots': not_receiving_dots,
            'receiving_dots': receiving_dots
        }

    def _get_monthly_activity(self):
        """
        Get employees with fewest and most dots received per month (average over actual active period)
        Returns format matching: { fewerDotReceivers: [], mostDotReceivers: [] }
        """
        one_year_ago = timezone.now() - timedelta(days=365)
        now = timezone.now()
        
        # Single query with annotation
        active_users = User.objects.filter(
            is_active=True,
            role__in=['team_member', 'manager']
        ).annotate(
            total_dots_year=Count(
                'dots_received_by__details',
                filter=models.Q(dots_received_by__created_at__gte=one_year_ago)
            )
        )
        
        user_stats = []
        for user in active_users:
            # Calculate actual months active
            start_date = max(user.date_joined, one_year_ago) if user.date_joined else one_year_ago
            
            months_active = relativedelta(now, start_date).months + \
                          (relativedelta(now, start_date).years * 12)
            
            months_active = max(months_active, 1)
            
            total_dots = user.total_dots_year
            
            avg_per_month = total_dots / months_active if months_active > 0 else 0
            
            user_stats.append({
                'user_id': user.id,
                'first_name': user.first_name or '',
                'last_name': user.last_name or '',
                'dots_received': math.ceil(avg_per_month),
                'total_dots': total_dots
            })
        
        # Sort for fewest and most
        fewest_receivers = sorted(user_stats, key=lambda x: x['dots_received'])[:5]
        most_receivers = sorted(user_stats, key=lambda x: x['dots_received'], reverse=True)[:5]
        
        fewerDotReceivers = [{
            'user_id': stat['user_id'],
            'first_name': stat['first_name'],
            'last_name': stat['last_name'],
            'dots_received': stat['dots_received']
        } for stat in fewest_receivers]
        
        mostDotReceivers = [{
            'user_id': stat['user_id'],
            'first_name': stat['first_name'],
            'last_name': stat['last_name'],
            'dots_received': stat['dots_received']
        } for stat in most_receivers]
        
        return {
            'fewerDotReceivers': fewerDotReceivers,
            'mostDotReceivers': mostDotReceivers
        }

    def _get_feedback_types(self):
        """
        Get top 5 thumbs_up receivers and top 5 loop receivers with percentage breakdown
        Returns format: { thumbs_up: [], loop: [] }
        """
        try:
            thumbs_up_type = DotType.objects.get(type='thumbs_up')
            loop_type = DotType.objects.get(type='loop')
            ok_type = DotType.objects.get(type='ok')
        except DotType.DoesNotExist:
            return {
                'thumbs_up': [],
                'loop': []
            }
        
        active_users = User.objects.filter(
            is_active=True,
            role__in=['team_member', 'manager']
        )
        
        # Annotate users with counts for each type
        users_with_stats = active_users.annotate(
            thumbs_up_count=Count(
                'dots_received_by__details',
                filter=models.Q(dots_received_by__details__dot_type=thumbs_up_type) & ~models.Q(dots_received_by__dot_quality='bad')
            ),
            loop_count=Count(
                'dots_received_by__details',
                filter=models.Q(dots_received_by__details__dot_type=loop_type) & ~models.Q(dots_received_by__dot_quality='bad')
            ),
            ok_count=Count(
                'dots_received_by__details',
                filter=models.Q(dots_received_by__details__dot_type=ok_type) & ~models.Q(dots_received_by__dot_quality='bad')
            ),
            total_dots=Count(
                'dots_received_by__details',
                filter=~models.Q(dots_received_by__dot_quality='bad')
            )
        ).filter(total_dots__gt=0).annotate(
            thumbs_up_pct=Case(
                When(total_dots__gt=0, then=ExpressionWrapper(
                    F('thumbs_up_count') * 100.0 / F('total_dots'),
                    output_field=FloatField()
                )),
                default=0.0,
                output_field=FloatField()
            ),
            loop_pct=Case(
                When(total_dots__gt=0, then=ExpressionWrapper(
                    F('loop_count') * 100.0 / F('total_dots'),
                    output_field=FloatField()
                )),
                default=0.0,
                output_field=FloatField()
            )
        )
        
        # Top 5 thumbs up receivers (by percentage)
        top_thumbs_up = users_with_stats.order_by('-thumbs_up_pct', '-total_dots')[:5]
        
        # Top 5 loop receivers (by percentage)
        top_loop = users_with_stats.order_by('-loop_pct', '-total_dots')[:5]
        
        # Format data with percentage breakdown
        def format_feedback_data(users):
            result = []
            for user in users:
                thumbs_up_count = user.thumbs_up_count
                loop_count = user.loop_count
                ok_count = user.ok_count
                total = user.total_dots
                
                if total > 0:
                    # Calculate raw percentages
                    raw_thumbs = (thumbs_up_count / total) * 100
                    raw_loop = (loop_count / total) * 100
                    raw_ok = (ok_count / total) * 100
                    
                    # Get integer parts
                    thumbs_int = int(raw_thumbs)
                    loop_int = int(raw_loop)
                    ok_int = int(raw_ok)
                    
                    # Calculate remainders
                    thumbs_rem = raw_thumbs - thumbs_int
                    loop_rem = raw_loop - loop_int
                    ok_rem = raw_ok - ok_int
                    
                    # Calculate sum of integer parts and difference from 100
                    current_sum = thumbs_int + loop_int + ok_int
                    diff = 100 - current_sum
                    
                    # Distribute difference to largest remainders
                    remainders = [
                        ('thumbs', thumbs_rem),
                        ('loop', loop_rem),
                        ('ok', ok_rem)
                    ]
                    # Sort by remainder descending
                    remainders.sort(key=lambda x: x[1], reverse=True)
                    
                    # Add 1 to the top 'diff' items
                    adjustments = {'thumbs': 0, 'loop': 0, 'ok': 0}
                    for i in range(diff):
                        key = remainders[i][0]
                        adjustments[key] = 1
                        
                    thumbs_up_percentage = thumbs_int + adjustments['thumbs']
                    loop_percentage = loop_int + adjustments['loop']
                    ok_percentage = ok_int + adjustments['ok']
                else:
                    thumbs_up_percentage = 0
                    loop_percentage = 0
                    ok_percentage = 0
                
                result.append({
                    'user_id': user.id,
                    'first_name': user.first_name or '',
                    'last_name': user.last_name or '',
                    'thumbs_up_percentage': thumbs_up_percentage,
                    'loop_percentage': loop_percentage,
                    'ok_percentage': ok_percentage,
                    'total_dots': total
                })
            return result
        
        return {
            'thumbs_up': format_feedback_data(top_thumbs_up),
            'loop': format_feedback_data(top_loop)
        }
