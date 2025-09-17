# dots/views.py
import csv
import logging

import pandas as pd
from core.authentication import AdminSessionAuthentication
from core.permissions import IsAdminUser, IsBusinessAdmin
from django.db import transaction
from django.db.models import Count, Max
from django.http import HttpResponse
from django.shortcuts import render
from drf_spectacular.openapi import OpenApiTypes
from drf_spectacular.utils import (OpenApiExample, OpenApiResponse,
                                   extend_schema)
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ViewSet
from user.models import User

# Set up logger
logger = logging.getLogger('api.business')

from .models import DotsCategory, DotsDetails, DotsGiven, DotsLabel
from .serializers import (CSVUploadSerializer, DotsCategorySerializer,
                          DotsCategoryWithLabelsSerializer,
                          DotsGivenCreateSerializer,
                          DotsGivenMultiResponseSerializer,
                          DotsGivenResponseSerializer,
                          DotsGivenUpdateResponseSerializer,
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
        categories = DotsCategory.objects.prefetch_related('dotslabel_set').all()
        serializer = DotsCategoryWithLabelsSerializer(categories, many=True)
        return Response(serializer.data)
    
class GiveDotsView(APIView):
    permission_classes = [IsAuthenticated]
    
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
                
                # Update giver's total count once
                request.user.dots_given += total_details
                request.user.save()
                
                # Update each receiver's count
                for dots_given in dots_list:
                    details_count = dots_given.details.count()
                    dots_given.receiver.dots_received += details_count
                    dots_given.receiver.save()
                
                response_serializer = DotsGivenMultiResponseSerializer(dots_list)
                return Response(response_serializer.data, status=status.HTTP_201_CREATED)
            else:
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
        summary="Get dots record for editing",
        description="Retrieve a specific dots record with details for editing",
        responses={
            200: DotsGivenResponseSerializer,
            403: OpenApiResponse(description="Permission denied - not the giver"),
            404: OpenApiResponse(description="Dots record not found")
        }
    )
    def get(self, request, pk):
        """Get dots record for editing"""
        try:
            dots_given = self.get_object(pk)
            serializer = DotsGivenResponseSerializer(dots_given, context={'request': request})
            return Response(serializer.data, status=status.HTTP_200_OK)
        
        except PermissionDenied as e:
            return Response({'error': str(e)}, status=status.HTTP_403_FORBIDDEN)
        except NotFound as e:
            return Response({'error': str(e)}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f"Error fetching dots record {pk}: {str(e)}")
            return Response(
                {'error': 'Failed to fetch dots record'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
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
                        
                        # Update or create DotsLabel based on unique category + label combination
                        label_obj, label_created = DotsLabel.objects.get_or_create(
                            category=category,
                            label=label_text
                        )
                        
                        if label_created:
                            results['created'] += 1
                        else:
                            results['updated'] += 1
                            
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
        # Get the target user
        try:
            user = User.objects.get(id=user_id, is_active=True)
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)
        
        # 1. Basic stats
        total_dots_given = user.dots_given
        total_dots_received = user.dots_received
        
        # 2. Dots breakdown by type
        dots_given_by_type = DotsDetails.objects.filter(
            dot__giver=user
        ).values('dot_type__type').annotate(count=Count('id'))
        
        dots_received_by_type = DotsDetails.objects.filter(
            dot__receiver=user
        ).values('dot_type__type').annotate(count=Count('id'))
        
        # Convert to dict
        given_breakdown = {item['dot_type__type']: item['count'] for item in dots_given_by_type}
        received_breakdown = {item['dot_type__type']: item['count'] for item in dots_received_by_type}
        
        # 3. Last activity dates
        last_given = DotsGiven.objects.filter(giver=user).aggregate(
            last_date=Max('created_at')
        )['last_date']
        
        last_received = DotsGiven.objects.filter(receiver=user).aggregate(
            last_date=Max('created_at')
        )['last_date']
        
        # 4. Top 3 users I received dots from (with sentiment breakdown)
        top_givers_data = DotsDetails.objects.filter(
            dot__receiver=user
        ).values(
            'dot__giver__id', 'dot__giver__email', 'dot__giver__first_name', 
            'dot__giver__last_name', 'dot_type__type', 'dot__giver__is_active'
        ).annotate(count=Count('id'))
        
        # Group by giver and calculate totals
        giver_stats = {}
        for item in top_givers_data:
            giver_id = item['dot__giver__id']
            if giver_id not in giver_stats:
                giver_stats[giver_id] = {
                    'id': giver_id,
                    'email': item['dot__giver__email'],
                    'is_active' : item['dot__giver__is_active'],
                    'first_name': item['dot__giver__first_name'],
                    'last_name': item['dot__giver__last_name'],
                    'thumbs_up_count': 0,
                    'ok_count': 0,
                    'loop_count': 0,
                    'total_dots': 0
                }
            
            dot_type = item['dot_type__type']
            count = item['count']
            if dot_type == 'thumbs_up':
                giver_stats[giver_id]['thumbs_up_count'] = count
            elif dot_type == 'ok':
                giver_stats[giver_id]['ok_count'] = count
            elif dot_type == 'loop':
                giver_stats[giver_id]['loop_count'] = count
            
            giver_stats[giver_id]['total_dots'] += count
        
        # Sort and get top 3
        top_givers = sorted(giver_stats.values(), key=lambda x: x['total_dots'], reverse=True)[:3]
        
        # Add full_name to each
        for giver in top_givers:
            giver['full_name'] = f"{giver['first_name']} {giver['last_name']}".strip() or giver['email'].split('@')[0]
        
        # 5. Top 3 users I gave dots to (similar logic)
        top_receivers_data = DotsDetails.objects.filter(
            dot__giver=user
        ).values(
            'dot__receiver__id', 'dot__receiver__email', 'dot__receiver__first_name',
            'dot__receiver__last_name', 'dot_type__type'
        ).annotate(count=Count('id'))
        
        receiver_stats = {}
        for item in top_receivers_data:
            receiver_id = item['dot__receiver__id']
            if receiver_id not in receiver_stats:
                receiver_stats[receiver_id] = {
                    'id': receiver_id,
                    'email': item['dot__receiver__email'],
                    'first_name': item['dot__receiver__first_name'],
                    'last_name': item['dot__receiver__last_name'],
                    'thumbs_up_count': 0,
                    'ok_count': 0,
                    'loop_count': 0,
                    'total_dots': 0
                }
            
            dot_type = item['dot_type__type']
            count = item['count']
            if dot_type == 'thumbs_up':
                receiver_stats[receiver_id]['thumbs_up_count'] = count
            elif dot_type == 'ok':
                receiver_stats[receiver_id]['ok_count'] = count
            elif dot_type == 'loop':
                receiver_stats[receiver_id]['loop_count'] = count
                
            receiver_stats[receiver_id]['total_dots'] += count
        
        top_receivers = sorted(receiver_stats.values(), key=lambda x: x['total_dots'], reverse=True)[:3]
        
        for receiver in top_receivers:
            receiver['full_name'] = f"{receiver['first_name']} {receiver['last_name']}".strip() or receiver['email'].split('@')[0]
        
        # 6. Top 10 attributes I received (with sentiment breakdown)
        top_received_attr_data = DotsDetails.objects.filter(
            dot__receiver=user
        ).values(
            'label__label', 'label__category__name', 'dot_type__type'
        ).annotate(count=Count('id'))
        
        # Group attributes
        attr_received_stats = {}
        for item in top_received_attr_data:
            key = (item['label__label'], item['label__category__name'])
            if key not in attr_received_stats:
                attr_received_stats[key] = {
                    'label_text': item['label__label'],
                    'category_name': item['label__category__name'],
                    'thumbs_up_count': 0,
                    'ok_count': 0,
                    'loop_count': 0,
                    'total_count': 0
                }
            
            dot_type = item['dot_type__type']
            count = item['count']
            if dot_type == 'thumbs_up':
                attr_received_stats[key]['thumbs_up_count'] = count
            elif dot_type == 'ok':
                attr_received_stats[key]['ok_count'] = count
            elif dot_type == 'loop':
                attr_received_stats[key]['loop_count'] = count
                
            attr_received_stats[key]['total_count'] += count
        
        top_received_attrs = sorted(attr_received_stats.values(), key=lambda x: x['total_count'], reverse=True)[:10]
        
        # 7. Top 10 attributes I gave (similar logic)
        top_given_attr_data = DotsDetails.objects.filter(
            dot__giver=user
        ).values(
            'label__label', 'label__category__name', 'dot_type__type'
        ).annotate(count=Count('id'))
        
        attr_given_stats = {}
        for item in top_given_attr_data:
            key = (item['label__label'], item['label__category__name'])
            if key not in attr_given_stats:
                attr_given_stats[key] = {
                    'label_text': item['label__label'],
                    'category_name': item['label__category__name'], 
                    'thumbs_up_count': 0,
                    'ok_count': 0,
                    'loop_count': 0,
                    'total_count': 0
                }
                
            dot_type = item['dot_type__type']
            count = item['count']
            if dot_type == 'thumbs_up':
                attr_given_stats[key]['thumbs_up_count'] = count
            elif dot_type == 'ok':
                attr_given_stats[key]['ok_count'] = count
            elif dot_type == 'loop':
                attr_given_stats[key]['loop_count'] = count
                
            attr_given_stats[key]['total_count'] += count
            
        top_given_attrs = sorted(attr_given_stats.values(), key=lambda x: x['total_count'], reverse=True)[:10]
        
        # Prepare response - Summary only
        response_data = {
            'total_dots_given': total_dots_given,
            'total_dots_received': total_dots_received,
            'dots_given_by_type': given_breakdown,
            'dots_received_by_type': received_breakdown,
            'last_dot_given': last_given,
            'last_dot_received': last_received,
            
            'most_dots_received_from': top_givers,
            'most_dots_given_to': top_receivers,
            
            'top_attributes_received': top_received_attrs,
            'top_attributes_given': top_given_attrs,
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
        ).order_by('-created_at')
        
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
        
