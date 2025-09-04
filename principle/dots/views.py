# dots/views.py
import csv

import pandas as pd
from core.authentication import AdminSessionAuthentication
from core.permissions import IsAdminUser
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import render
from drf_spectacular.openapi import OpenApiTypes
from drf_spectacular.utils import (OpenApiExample, OpenApiResponse,
                                   extend_schema)
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ViewSet

from .models import DotsCategory, DotsLabel
from .serializers import (CSVUploadSerializer,
                          DotsCategoryWithLabelsSerializer,
                          DotsGivenCreateSerializer,
                          DotsGivenResponseSerializer)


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
        summary="Give dots to a colleague",
        description="Give recognition dots to another user using category names, label text, and dot type names",
        request=DotsGivenCreateSerializer,
        responses={
            201: DotsGivenResponseSerializer,
            400: OpenApiResponse(description="Validation errors")
        },
        examples=[
            OpenApiExample(
                'Give dots request',
                value={
                    "receiver_email": "colleague@example.com",
                    "comment": "Great teamwork and communication on the project!",
                    "details": [
                        {
                            "category_name": "Creating Value",
                            "label_text": "Envisioned a plan all the way through",
                            "dot_type_name": "thumbs_up"
                        },
                        {
                            "category_name": "Communicating Well",
                            "label_text": "Listened well",
                            "dot_type_name": "okay"
                        },
                        {
                            "category_name": "Safeguarding Value", 
                            "label_text": "Held oneself accountable",
                            "dot_type_name": "thumbs_up"
                        }
                    ]
                },
                request_only=True
            )
        ]
    )
    def post(self, request):
        serializer = DotsGivenCreateSerializer(data=request.data, context={'request': request})
        
        if serializer.is_valid():
            dots_given = serializer.save()
            
            # Count the number of details given
            details_count = dots_given.details.count()
            
            # Update user dot counts based on number of details
            request.user.dots_given += details_count
            request.user.save()
            
            dots_given.receiver.dots_received += details_count
            dots_given.receiver.save()
            
            # Return detailed response
            response_serializer = DotsGivenResponseSerializer(dots_given)
            return Response(response_serializer.data, status=status.HTTP_201_CREATED)
        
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
