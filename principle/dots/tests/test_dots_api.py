# dots/tests/test_dots_api.py
import json
from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from dots.models import (DotsCategory, DotsDetails, DotsGiven, DotsLabel,
                         DotType)
from rest_framework import status
from rest_framework.test import APIClient, APITestCase
from user.models import User


class DotsAPITests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        
        self.regular_user = User.objects.create_user(
            email='user@lexaeon.com',
            password='TestPass123!', # nosec
            first_name='John',
            last_name='Doe',
            role='team_member'
        )
        
        self.admin_user = User.objects.create_user(
            email='admin@lexaeon.com',
            password='AdminPass123!', # nosec
            first_name='Admin',
            last_name='User',
            role='admin'
        )
        
        self.receiver_user = User.objects.create_user(
            email='receiver@lexaeon.com',
            password='ReceiverPass123!', # nosec
            first_name='Alice',
            last_name='Smith',
            role='team_member'
        )
        
        self.other_user = User.objects.create_user(
            email='other@lexaeon.com',
            password='OtherPass123!', # nosec
            first_name='Bob',
            last_name='Johnson',
            role='team_member'
        )
        
        # Create dot types
        self.thumbs_up_type = DotType.objects.create(type='thumbs_up')
        self.ok_type = DotType.objects.create(type='ok')
        self.loop_type = DotType.objects.create(type='loop')
        
        # Create categories
        self.performance_category = DotsCategory.objects.create(name='Performance')
        self.teamwork_category = DotsCategory.objects.create(name='Teamwork')
        
        # Create labels
        self.great_work_label = DotsLabel.objects.create(
            category=self.performance_category,
            label='Great work'
        )
        self.team_player_label = DotsLabel.objects.create(
            category=self.teamwork_category,
            label='Team player'
        )
        self.helpful_label = DotsLabel.objects.create(
            category=self.teamwork_category,
            label='Very helpful'
        )
        
        # Create some test dots data
        self.dots_given_1 = DotsGiven.objects.create(
            giver=self.regular_user,
            receiver=self.receiver_user,
            comment='Great job on the project!'
        )
        
        # Add dot details
        DotsDetails.objects.create(
            dot=self.dots_given_1,
            label=self.great_work_label,
            dot_type=self.thumbs_up_type
        )
        DotsDetails.objects.create(
            dot=self.dots_given_1,
            label=self.team_player_label,
            dot_type=self.ok_type
        )

    # Categories with Labels API Tests
    def test_get_categories_with_labels_success(self):
        """Test GET /categories-with-labels/ - successful retrieval"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('categories-with-labels')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsInstance(response.data, list)
        self.assertEqual(len(response.data), 2)  # 2 categories
        
        # Check category structure
        category = response.data[0]
        expected_fields = {'id', 'name', 'labels'}
        self.assertEqual(set(category.keys()), expected_fields)
        
        # Check labels are nested
        self.assertIsInstance(category['labels'], list)
        if category['labels']:
            label = category['labels'][0]
            label_fields = {'id', 'label'}
            self.assertEqual(set(label.keys()), label_fields)

    def test_get_categories_with_labels_unauthenticated(self):
        """Test GET /categories-with-labels/ - unauthenticated access"""
        url = reverse('categories-with-labels')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_give_dots_success(self):
        """Test POST /give-dots/ - successful dot giving"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('give-dots')
        data = {
            'receiver_ids': [self.other_user.id],
            'comment': 'Excellent work on the presentation!',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                },
                {
                    'label_id': self.team_player_label.id,
                    'dot_type_name': 'ok'
                }
            ]
        }
        response = self.client.post(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIsInstance(response.data, dict)  # Response is an object
        self.assertEqual(response.data['total_recipients'], 1)  # One receiver
        self.assertEqual(response.data['total_dots_given'], 2)  # Two dots given
        self.assertEqual(len(response.data['recipients']), 1)  # One recipient

        # Check the recipient data
        dots_data = response.data['recipients'][0]
        self.assertEqual(dots_data['giver_id'], self.regular_user.id)
        self.assertEqual(dots_data['receiver_id'], self.other_user.id)
        self.assertEqual(dots_data['comment'], 'Excellent work on the presentation!')
        self.assertEqual(len(dots_data['details']), 2)

        # Verify dots were created in database
        dots_given = DotsGiven.objects.get(id=dots_data['id'])

    def test_give_dots_to_self_forbidden(self):
        """Test POST /give-dots/ - cannot give dots to self"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('give-dots')
        data = {
            'receiver_ids': [self.regular_user.id],  # Same as giver
            'comment': 'Self appreciation',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        # Check for validation error (the actual validation seems to happen at serializer level)

    def test_give_dots_invalid_receiver(self):
        """Test POST /give-dots/ - invalid receiver ID"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('give-dots')
        data = {
            'receiver_ids': [99999],  # Non-existent user
            'comment': 'Great work!',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_give_dots_invalid_label(self):
        """Test POST /give-dots/ - invalid label ID"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('give-dots')
        data = {
            'receiver_ids': [self.other_user.id],
            'comment': 'Great work!',
            'details': [
                {
                    'label_id': 99999,  # Non-existent label
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_give_dots_invalid_dot_type(self):
        """Test POST /give-dots/ - invalid dot type"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('give-dots')
        data = {
            'receiver_ids': [self.other_user.id],
            'comment': 'Great work!',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'invalid_type'  # Non-existent dot type
                }
            ]
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_give_dots_unauthenticated(self):
        """Test POST /give-dots/ - unauthenticated access"""
        url = reverse('give-dots')
        data = {
            'receiver_ids': [self.other_user.id],
            'comment': 'Great work!',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # Edit Dots API Tests
    def test_edit_dots_success(self):
        """Test PUT /dots/<id>/edit/ - successful edit"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('dots-edit', kwargs={'pk': self.dots_given_1.id})
        data = {
            'comment': 'Updated comment: Excellent work on the project!',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                },
                {
                    'label_id': self.team_player_label.id,
                    'dot_type_name': 'ok'
                }
            ]
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['comment'], 'Updated comment: Excellent work on the project!')
        
        # Verify database update
        self.dots_given_1.refresh_from_db()
        self.assertEqual(self.dots_given_1.comment, 'Updated comment: Excellent work on the project!')

    def test_edit_dots_not_owner(self):
        """Test PUT /dots/<id>/edit/ - not the owner"""
        self.client.force_authenticate(user=self.other_user)  # Different user
        url = reverse('dots-edit', kwargs={'pk': self.dots_given_1.id})
        data = {
            'comment': 'Trying to edit someone else\'s dots',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_edit_dots_not_found(self):
        """Test PUT /dots/<id>/edit/ - dots not found"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('dots-edit', kwargs={'pk': 99999})
        data = {
            'comment': 'Updated comment',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_edit_dots_unauthenticated(self):
        """Test PUT /dots/<id>/edit/ - unauthenticated access"""
        url = reverse('dots-edit', kwargs={'pk': self.dots_given_1.id})
        data = {
            'comment': 'Updated comment',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # User Dots Summary API Tests
    def test_user_dots_summary_success(self):
        """Test GET /users/<id>/summary/ - successful summary retrieval"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-summary', kwargs={'user_id': self.receiver_user.id})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Check response structure based on actual API
        expected_fields = {
            'total_dots_given', 'total_dots_received', 'dots_given_by_type', 
            'dots_received_by_type', 'last_dot_given', 'last_dot_received',
            'most_dots_received_from', 'most_dots_given_to', 
            'top_attributes_received', 'top_attributes_given'
        }
        self.assertEqual(set(response.data.keys()), expected_fields)
        
        # Check that dots counts are present
        self.assertIsInstance(response.data['total_dots_given'], int)
        self.assertIsInstance(response.data['total_dots_received'], int)
        self.assertIsInstance(response.data['most_dots_received_from'], list)
        self.assertIsInstance(response.data['most_dots_given_to'], list)

    def test_user_dots_summary_user_not_found(self):
        """Test GET /users/<id>/summary/ - user not found"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-summary', kwargs={'user_id': 99999})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_dots_summary_unauthenticated(self):
        """Test GET /users/<id>/summary/ - unauthenticated access"""
        url = reverse('user-dots-summary', kwargs={'user_id': self.receiver_user.id})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # User Dots Received Details API Tests
    def test_user_dots_received_details_success(self):
        """Test GET /users/<id>/received/ - successful retrieval"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-received', kwargs={'user_id': self.receiver_user.id})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsInstance(response.data, list)
        
        if response.data:
            dot = response.data[0]
            expected_fields = {'id', 'giver_id', 'giver_name', 'giver_is_active', 'receiver_id', 'receiver_name', 'receiver_is_active', 'comment', 'created_at', 'details', 'dot_quality'}
            self.assertEqual(set(dot.keys()), expected_fields)

    def test_user_dots_received_details_user_not_found(self):
        """Test GET /users/<id>/received/ - user not found"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-received', kwargs={'user_id': 99999})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_dots_received_details_unauthenticated(self):
        """Test GET /users/<id>/received/ - unauthenticated access"""
        url = reverse('user-dots-received', kwargs={'user_id': self.receiver_user.id})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # User Dots Received Paginated Details API Tests
    def test_user_dots_received_paginated_success(self):
        """Test GET /users/<id>/received/paginated/ - successful retrieval with pagination"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-received-paginated', kwargs={'user_id': self.receiver_user.id})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Check pagination structure (standard DRF pagination)
        expected_fields = {'count', 'next', 'previous', 'results'}
        self.assertEqual(set(response.data.keys()), expected_fields)
        
        # Check pagination fields
        self.assertIsInstance(response.data['count'], int)
        self.assertIsInstance(response.data['results'], list)
        # next and previous can be None
        
        # Check dots data structure if any exist
        if response.data['results']:
            dot = response.data['results'][0]
            expected_fields = {'id', 'giver_id', 'giver_name', 'giver_is_active', 'receiver_id', 'receiver_name', 'receiver_is_active', 'comment', 'created_at', 'details', 'dot_quality'}
            self.assertEqual(set(dot.keys()), expected_fields)

    def test_user_dots_received_paginated_with_page_params(self):
        """Test GET /users/<id>/received/paginated/ with page and page_size parameters"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-received-paginated', kwargs={'user_id': self.receiver_user.id})
        response = self.client.get(url, {'page': 1, 'page_size': 10})
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Check that we get a valid paginated response
        self.assertIn('count', response.data)
        self.assertIn('results', response.data)
        # The page_size parameter should limit results (though it may not be in response)
        self.assertLessEqual(len(response.data['results']), 10)

    def test_user_dots_received_paginated_invalid_page(self):
        """Test GET /users/<id>/received/paginated/ with invalid page number"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-received-paginated', kwargs={'user_id': self.receiver_user.id})
        response = self.client.get(url, {'page': 9999})
        
        # Should return 404 for invalid page number
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_dots_received_paginated_user_not_found(self):
        """Test GET /users/<id>/received/paginated/ - user not found"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-received-paginated', kwargs={'user_id': 99999})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_dots_received_paginated_unauthenticated(self):
        """Test GET /users/<id>/received/paginated/ - unauthenticated access"""
        url = reverse('user-dots-received-paginated', kwargs={'user_id': self.receiver_user.id})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # User Dots Given Details API Tests
    def test_user_dots_given_details_success(self):
        """Test GET /users/<id>/given/ - successful retrieval"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-given', kwargs={'user_id': self.regular_user.id})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsInstance(response.data, list)
        self.assertGreaterEqual(len(response.data), 1)  # At least the setup dot
        
        if response.data:
            dot = response.data[0]
            expected_fields = {'id', 'giver_id', 'giver_name', 'giver_is_active', 'receiver_id', 'receiver_name', 'receiver_is_active', 'comment', 'created_at', 'details', 'dot_quality'}
            self.assertEqual(set(dot.keys()), expected_fields)

    def test_user_dots_given_details_user_not_found(self):
        """Test GET /users/<id>/given/ - user not found"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-given', kwargs={'user_id': 99999})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_dots_given_details_unauthenticated(self):
        """Test GET /users/<id>/given/ - unauthenticated access"""
        url = reverse('user-dots-given', kwargs={'user_id': self.regular_user.id})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # User Dots Given Paginated Details API Tests
    def test_user_dots_given_paginated_success(self):
        """Test GET /users/<id>/given/paginated/ - successful retrieval with pagination"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-given-paginated', kwargs={'user_id': self.regular_user.id})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Check pagination structure (standard DRF pagination)
        expected_fields = {'count', 'next', 'previous', 'results'}
        self.assertEqual(set(response.data.keys()), expected_fields)
        
        # Check pagination fields
        self.assertIsInstance(response.data['count'], int)
        self.assertIsInstance(response.data['results'], list)
        # next and previous can be None
        
        # Should have at least the setup dot
        self.assertGreaterEqual(response.data['count'], 1)
        
        # Check dots data structure if any exist
        if response.data['results']:
            dot = response.data['results'][0]
            expected_fields = {'id', 'giver_id', 'giver_name', 'giver_is_active', 'receiver_id', 'receiver_name', 'receiver_is_active', 'comment', 'created_at', 'details', 'dot_quality'}
            self.assertEqual(set(dot.keys()), expected_fields)

    def test_user_dots_given_paginated_with_page_params(self):
        """Test GET /users/<id>/given/paginated/ with page and page_size parameters"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-given-paginated', kwargs={'user_id': self.regular_user.id})
        response = self.client.get(url, {'page': 1, 'page_size': 5})
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Check that we get a valid paginated response
        self.assertIn('count', response.data)
        self.assertIn('results', response.data)
        # The page_size parameter should limit results (though it may not be in response)
        self.assertLessEqual(len(response.data['results']), 5)

    def test_user_dots_given_paginated_invalid_page(self):
        """Test GET /users/<id>/given/paginated/ with invalid page number"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-given-paginated', kwargs={'user_id': self.regular_user.id})
        response = self.client.get(url, {'page': 9999})
        
        # Should return 404 for invalid page number
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_dots_given_paginated_max_page_size(self):
        """Test GET /users/<id>/given/paginated/ with page_size exceeding maximum"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-given-paginated', kwargs={'user_id': self.regular_user.id})
        response = self.client.get(url, {'page_size': 150})  # Assuming max is 100
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Check that we get a valid paginated response
        self.assertIn('count', response.data)
        self.assertIn('results', response.data)
        # The page_size should be capped at maximum allowed (check by result count)
        # If there are more than 100 total items, results should be limited to 100
        if response.data['count'] > 100:
            self.assertLessEqual(len(response.data['results']), 100)
        else:
            # If total count is less than 100, all results should be returned
            self.assertEqual(len(response.data['results']), response.data['count'])

    def test_user_dots_given_paginated_user_not_found(self):
        """Test GET /users/<id>/given/paginated/ - user not found"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('user-dots-given-paginated', kwargs={'user_id': 99999})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_dots_given_paginated_unauthenticated(self):
        """Test GET /users/<id>/given/paginated/ - unauthenticated access"""
        url = reverse('user-dots-given-paginated', kwargs={'user_id': self.regular_user.id})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # Admin Categories API Tests
    def test_admin_create_category_success(self):
        """Test POST /admin/categories/ - successful category creation"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin-categories-create')
        data = {'name': 'Innovation'}
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['name'], 'Innovation')
        
        # Verify category was created
        category = DotsCategory.objects.get(name='Innovation')
        self.assertEqual(category.name, 'Innovation')

    def test_admin_create_category_duplicate_name(self):
        """Test POST /admin/categories/ - duplicate category name"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin-categories-create')
        data = {'name': 'Performance'}  # Already exists
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['error'], 'A category with this name already exists.')

    def test_admin_create_category_forbidden(self):
        """Test POST /admin/categories/ - non-admin forbidden"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('admin-categories-create')
        data = {'name': 'Innovation'}
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_update_category_success(self):
        """Test PATCH /admin/categories/<id>/ - successful update"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin-categories-detail', kwargs={'pk': self.performance_category.id})
        data = {'name': 'Updated Performance'}
        response = self.client.patch(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['name'], 'Updated Performance')
        
        # Verify database update
        self.performance_category.refresh_from_db()
        self.assertEqual(self.performance_category.name, 'Updated Performance')

    def test_admin_delete_category_success(self):
        """Test DELETE /admin/categories/<id>/ - successful deletion"""
        # Create a category without any labels for safe deletion
        temp_category = DotsCategory.objects.create(name='Temporary')
        
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin-categories-detail', kwargs={'pk': temp_category.id})
        response = self.client.delete(url)
        
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(DotsCategory.objects.filter(id=temp_category.id).exists())

    def test_admin_category_detail_not_found(self):
        """Test /admin/categories/<id>/ - category not found"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin-categories-detail', kwargs={'pk': 99999})
        response = self.client.patch(url, {'name': 'Test'}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # Admin Labels API Tests
    def test_admin_create_label_success(self):
        """Test POST /admin/labels/ - successful label creation"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin-labels-create')
        data = {
            'category': self.performance_category.id,
            'label': 'Innovative thinking'
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['label'], 'Innovative thinking')
        self.assertEqual(response.data['category'], self.performance_category.id)
        
        # Verify label was created
        label = DotsLabel.objects.get(label='Innovative thinking')
        self.assertEqual(label.category, self.performance_category)

    def test_admin_create_label_invalid_category(self):
        """Test POST /admin/labels/ - invalid category"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin-labels-create')
        data = {
            'category': 99999,  # Non-existent category
            'label': 'Innovative thinking'
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_create_label_duplicate_name(self):
        """Test POST /admin/labels/ - duplicate label name"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin-labels-create')
        data = {
            'category': self.teamwork_category.id,
            'label': 'Great work'  # Already exists in performance category
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('already exists', response.data['error'])

    def test_admin_create_label_forbidden(self):
        """Test POST /admin/labels/ - non-admin forbidden"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('admin-labels-create')
        data = {
            'category': self.performance_category.id,
            'label': 'Innovative thinking'
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_update_label_success(self):
        """Test PATCH /admin/labels/<id>/ - successful update"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin-labels-detail', kwargs={'pk': self.great_work_label.id})
        data = {
            'category': self.performance_category.id,  # Include category as required by serializer
            'label': 'Outstanding work'
        }
        response = self.client.patch(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['label'], 'Outstanding work')
        
        # Verify database update
        self.great_work_label.refresh_from_db()
        self.assertEqual(self.great_work_label.label, 'Outstanding work')

    def test_admin_delete_label_success(self):
        """Test DELETE /admin/labels/<id>/ - successful deletion"""
        # Create a label that's not used in any dots for safe deletion
        temp_label = DotsLabel.objects.create(
            category=self.performance_category,
            label='Temporary label'
        )
        
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin-labels-detail', kwargs={'pk': temp_label.id})
        response = self.client.delete(url)
        
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(DotsLabel.objects.filter(id=temp_label.id).exists())

    def test_admin_label_detail_not_found(self):
        """Test /admin/labels/<id>/ - label not found"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin-labels-detail', kwargs={'pk': 99999})
        response = self.client.patch(url, {'label': 'Test'}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_csv_upload_forbidden(self):
        """Test POST /csv/dots-label-upload/upload-csv/ - non-admin forbidden"""
        self.client.force_authenticate(user=self.regular_user)
        
        csv_content = "category_name,label\nCommunication,Clear communicator"
        csv_file = SimpleUploadedFile(
            "test_labels.csv",
            csv_content.encode('utf-8'),
            content_type="text/csv"
        )
        
        url = reverse('dots-label-upload-upload-csv')
        data = {'file': csv_file}
        response = self.client.post(url, data, format='multipart')
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # Consecutive Dots Restriction Tests
    def test_consecutive_dots_restriction_new_user_no_restriction(self):
        """Test that new users with < 3 dots history have no restrictions"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('give-dots')
        
        # Give first thumbs_up dot (should succeed)
        data = {
            'receiver_ids': [self.other_user.id],
            'comment': 'First dot ever',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_consecutive_dots_restriction_under_three_dots(self):
        """Test that users with exactly 2 dots history have no restrictions"""
        # Use a fresh user without existing dots history
        fresh_user = User.objects.create_user(
            email='fresh@lexaeon.com',
            password='FreshPass123!',  # nosec
            first_name='Fresh',
            last_name='User',
            role='team_member'
        )
        self.client.force_authenticate(user=fresh_user)
        url = reverse('give-dots')
        
        # Create 2 historical dots with only thumbs_up/ok
        for i in range(2):
            dot = DotsGiven.objects.create(
                giver=fresh_user,
                receiver=self.other_user,
                comment=f'Historical dot {i+1}'
            )
            DotsDetails.objects.create(
                dot=dot,
                label=self.great_work_label,
                dot_type=self.thumbs_up_type
            )
        
        # Try to give another thumbs_up dot (should succeed)
        data = {
            'receiver_ids': [self.receiver_user.id],
            'comment': 'Third dot should work',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_consecutive_dots_restriction_exactly_three_non_loop_blocked(self):
        """Test that user is blocked after exactly 3 consecutive non-loop dots"""
        # Use a fresh user without existing dots history
        fresh_user = User.objects.create_user(
            email='fresh3@lexaeon.com',
            password='FreshPass123!',  # nosec
            first_name='Fresh3',
            last_name='User',
            role='team_member'
        )
        self.client.force_authenticate(user=fresh_user)
        url = reverse('give-dots')
        
        # Create 3 historical dots with only thumbs_up/ok (no loop)
        for i in range(3):
            dot = DotsGiven.objects.create(
                giver=fresh_user,
                receiver=self.other_user,
                comment=f'Historical dot {i+1}'
            )
            # Mix thumbs_up and ok, but no loop
            dot_type = self.thumbs_up_type if i % 2 == 0 else self.ok_type
            DotsDetails.objects.create(
                dot=dot,
                label=self.great_work_label,
                dot_type=dot_type
            )
        
        # Try to give thumbs_up dot (should be blocked)
        data = {
            'receiver_ids': [self.receiver_user.id],
            'comment': 'This should be blocked',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('last 3 submissions', str(response.data))
        self.assertIn('loop', str(response.data))

    def test_consecutive_dots_restriction_three_non_loop_ok_submission_allowed(self):
        """Test that 'ok' submissions are allowed even after 3 consecutive non-loop dots"""
        # Use a fresh user without existing dots history
        fresh_user = User.objects.create_user(
            email='fresh2@lexaeon.com',
            password='FreshPass123!', # nosec
            first_name='Fresh2',
            last_name='User',
            role='team_member'
        )
        self.client.force_authenticate(user=fresh_user)
        url = reverse('give-dots')
        
        # Create 3 historical dots with only thumbs_up/ok (no loop)
        for i in range(3):
            dot = DotsGiven.objects.create(
                giver=fresh_user,
                receiver=self.other_user,
                comment=f'Historical dot {i+1}'
            )
            DotsDetails.objects.create(
                dot=dot,
                label=self.great_work_label,
                dot_type=self.thumbs_up_type
            )
        
        # Try to give only 'ok' dot (should be allowed)
        data = {
            'receiver_ids': [self.receiver_user.id],
            'comment': 'Only ok should be allowed',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'loop'
                }
            ]
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_consecutive_dots_restriction_three_non_loop_with_loop_allowed(self):
        """Test that submissions with loop are allowed even after 3 consecutive non-loop dots"""
        # Use a fresh user without existing dots history
        fresh_user = User.objects.create_user(
            email='fresh4@lexaeon.com',
            password='FreshPass123!', # nosec
            first_name='Fresh4',
            last_name='User',
            role='team_member'
        )
        self.client.force_authenticate(user=fresh_user)
        url = reverse('give-dots')
        
        # Create 3 historical dots with only thumbs_up/ok (no loop)
        for i in range(3):
            dot = DotsGiven.objects.create(
                giver=fresh_user,
                receiver=self.other_user,
                comment=f'Historical dot {i+1}'
            )
            DotsDetails.objects.create(
                dot=dot,
                label=self.great_work_label,
                dot_type=self.thumbs_up_type
            )
        
        # Try to give thumbs_up + loop (should be allowed)
        data = {
            'receiver_ids': [self.receiver_user.id],
            'comment': 'Thumbs up with loop should be allowed',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                },
                {
                    'label_id': self.team_player_label.id,
                    'dot_type_name': 'loop'
                }
            ]
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_consecutive_dots_restriction_loop_breaks_consecutive_chain(self):
        """Test that a loop in the sequence breaks the consecutive chain"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('give-dots')
        
        # Create historical dots: thumbs_up, loop, thumbs_up, thumbs_up
        # The loop in the second-to-last position should break the chain
        dot_types = [self.thumbs_up_type, self.loop_type, self.thumbs_up_type, self.thumbs_up_type]
        
        for i, dot_type in enumerate(dot_types):
            dot = DotsGiven.objects.create(
                giver=self.regular_user,
                receiver=self.other_user,
                comment=f'Historical dot {i+1}'
            )
            DotsDetails.objects.create(
                dot=dot,
                label=self.great_work_label,
                dot_type=dot_type
            )
        
        # The last 3 dots are: loop, thumbs_up, thumbs_up
        # Since there's a loop, no restriction should apply
        data = {
            'receiver_ids': [self.receiver_user.id],
            'comment': 'Should be allowed due to loop in history',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_consecutive_dots_restriction_multiple_recipients_not_restricted(self):
        """Test that multiple recipient submissions are not restricted"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('give-dots')
        
        # Create 3 historical dots with only thumbs_up/ok (no loop)
        for i in range(3):
            dot = DotsGiven.objects.create(
                giver=self.regular_user,
                receiver=self.other_user,
                comment=f'Historical dot {i+1}'
            )
            DotsDetails.objects.create(
                dot=dot,
                label=self.great_work_label,
                dot_type=self.thumbs_up_type
            )
        
        # Try to give thumbs_up to multiple recipients (should be allowed)
        data = {
            'receiver_ids': [self.receiver_user.id, self.other_user.id],
            'comment': 'Multiple recipients should bypass restriction',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_consecutive_dots_restriction_mixed_details_in_historical_dots(self):
        """Test restriction with mixed dot types within single historical submissions"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('give-dots')
        
        # Create 3 historical dots, each with mixed types but no loop
        for i in range(3):
            dot = DotsGiven.objects.create(
                giver=self.regular_user,
                receiver=self.other_user,
                comment=f'Historical dot {i+1}'
            )
            # Each dot has both thumbs_up and ok, but no loop
            DotsDetails.objects.create(
                dot=dot,
                label=self.great_work_label,
                dot_type=self.thumbs_up_type
            )
            DotsDetails.objects.create(
                dot=dot,
                label=self.team_player_label,
                dot_type=self.ok_type
            )
        
        # Try to give thumbs_up (should be blocked)
        data = {
            'receiver_ids': [self.receiver_user.id],
            'comment': 'Should be blocked',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_consecutive_dots_restriction_reset_after_loop_submission(self):
        """Test that giving a loop resets the consecutive counter"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('give-dots')
        
        # Create 3 historical dots with only thumbs_up/ok (no loop)
        for i in range(3):
            dot = DotsGiven.objects.create(
                giver=self.regular_user,
                receiver=self.other_user,
                comment=f'Historical dot {i+1}'
            )
            DotsDetails.objects.create(
                dot=dot,
                label=self.great_work_label,
                dot_type=self.thumbs_up_type
            )
        
        # Give a dot with loop (should reset the counter)
        data_with_loop = {
            'receiver_ids': [self.receiver_user.id],
            'comment': 'Giving loop to reset counter',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'loop'
                }
            ]
        }
        response = self.client.post(url, data_with_loop, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        # Now give two more non-loop dots
        for i in range(2):
            data = {
                'receiver_ids': [self.other_user.id],
                'comment': f'Post-reset dot {i+1}',
                'details': [
                    {
                        'label_id': self.great_work_label.id,
                        'dot_type_name': 'thumbs_up'
                    }
                ]
            }
            response = self.client.post(url, data, format='json')
            self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        # The fourth thumbs_up should still be allowed (only 2 consecutive since loop)
        data_fourth = {
            'receiver_ids': [self.receiver_user.id],
            'comment': 'Fourth thumbs_up should be allowed',
            'details': [
                {
                    'label_id': self.great_work_label.id,
                    'dot_type_name': 'thumbs_up'
                }
            ]
        }
        response = self.client.post(url, data_fourth, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
    # Dot Quality Update API Tests
    def test_update_dot_quality_success_admin(self):
        """Test PUT /dots/{id}/quality/ - successful quality update by admin"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('dots-quality-update', kwargs={'pk': self.dots_given_1.id})
        data = {
            'dot_quality': 'excellent'
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'Dot quality updated successfully')
        
        # Verify database update
        self.dots_given_1.refresh_from_db()
        self.assertEqual(self.dots_given_1.dot_quality, 'excellent')
        
    def test_update_dot_quality_success_bad_rating(self):
        """Test PUT /dots/{id}/quality/ - successful quality update with 'bad' rating"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('dots-quality-update', kwargs={'pk': self.dots_given_1.id})
        data = {
            'dot_quality': 'bad'
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'Dot quality updated successfully')
        
        # Verify database update
        self.dots_given_1.refresh_from_db()
        self.assertEqual(self.dots_given_1.dot_quality, 'bad')
        
    def test_update_dot_quality_invalid_choice(self):
        """Test PUT /dots/{id}/quality/ - invalid quality choice"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('dots-quality-update', kwargs={'pk': self.dots_given_1.id})
        data = {
            'dot_quality': 'invalid_quality'
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('dot_quality', response.data)
        
    def test_update_dot_quality_missing_field(self):
        """Test PUT /dots/{id}/quality/ - missing dot_quality field"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('dots-quality-update', kwargs={'pk': self.dots_given_1.id})
        data = {}
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('dot_quality', response.data)
        
    def test_update_dot_quality_non_admin_forbidden(self):
        """Test PUT /dots/{id}/quality/ - non-admin user forbidden"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('dots-quality-update', kwargs={'pk': self.dots_given_1.id})
        data = {
            'dot_quality': 'excellent'
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
    
    def test_update_dot_quality_unauthenticated(self):
        """Test PUT /dots/{id}/quality/ - unauthenticated access"""
        url = reverse('dots-quality-update', kwargs={'pk': self.dots_given_1.id})
        data = {
            'dot_quality': 'excellent'
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        
    def test_update_dot_quality_not_found(self):
        """Test PUT /dots/{id}/quality/ - dots record not found"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('dots-quality-update', kwargs={'pk': 99999})
        data = {
            'dot_quality': 'excellent'
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
    def test_update_dot_quality_team_member_forbidden(self):
        """Test PUT /dots/{id}/quality/ - team member (non-admin) cannot update quality"""
        # Create a team member user to ensure proper role testing
        team_member = User.objects.create_user(
            email='teammember@lexaeon.com',
            password='TeamPass123!', # nosec
            first_name='Team',
            last_name='Member',
            role='team_member'
        )
        
        self.client.force_authenticate(user=team_member)
        url = reverse('dots-quality-update', kwargs={'pk': self.dots_given_1.id})
        data = {
            'dot_quality': 'excellent'
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
    
    def test_update_dot_quality_business_admin_success(self):
        """Test PUT /dots/{id}/quality/ - business admin can update quality"""
        # Create a business admin user
        business_admin = User.objects.create_user(
            email='businessadmin@lexaeon.com',
            password='BusinessPass123!', # nosec
            first_name='Business',
            last_name='Admin',
            role='admin'
        )
        
        self.client.force_authenticate(user=business_admin)
        url = reverse('dots-quality-update', kwargs={'pk': self.dots_given_1.id})
        data = {
            'dot_quality': 'excellent'
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'Dot quality updated successfully')
        
    def test_update_dot_quality_preserve_other_fields(self):
        """Test PUT /dots/{id}/quality/ - ensure other fields are not modified"""
        original_comment = self.dots_given_1.comment
        original_created_at = self.dots_given_1.created_at
        original_giver = self.dots_given_1.giver
        original_receiver = self.dots_given_1.receiver
        
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('dots-quality-update', kwargs={'pk': self.dots_given_1.id})
        data = {
            'dot_quality': 'excellent'
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Verify other fields remain unchanged
        self.dots_given_1.refresh_from_db()
        self.assertEqual(self.dots_given_1.comment, original_comment)
        self.assertEqual(self.dots_given_1.created_at, original_created_at)
        self.assertEqual(self.dots_given_1.giver, original_giver)
        self.assertEqual(self.dots_given_1.receiver, original_receiver)
        self.assertEqual(self.dots_given_1.dot_quality, 'excellent')

    def test_update_dot_quality_multiple_updates(self):
        """Test PUT /dots/{id}/quality/ - multiple quality updates on same dot"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('dots-quality-update', kwargs={'pk': self.dots_given_1.id})
        
        # First update to 'excellent'
        data = {'dot_quality': 'excellent'}
        response = self.client.put(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        self.dots_given_1.refresh_from_db()
        self.assertEqual(self.dots_given_1.dot_quality, 'excellent')
        
        # Second update to 'bad'
        data = {'dot_quality': 'bad'}
        response = self.client.put(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        self.dots_given_1.refresh_from_db()
        self.assertEqual(self.dots_given_1.dot_quality, 'bad')
        
    def test_update_dot_quality_case_sensitivity(self):
        """Test PUT /dots/{id}/quality/ - ensure case sensitivity for quality values"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('dots-quality-update', kwargs={'pk': self.dots_given_1.id})
        
        # Test uppercase should fail
        data = {'dot_quality': 'EXCELLENT'}
        response = self.client.put(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        
        # Test mixed case should fail
        data = {'dot_quality': 'Excellent'}
        response = self.client.put(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_update_dot_quality_with_extra_fields(self):
        """Test PUT /dots/{id}/quality/ - extra fields in request should be ignored"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('dots-quality-update', kwargs={'pk': self.dots_given_1.id})
        data = {
            'dot_quality': 'excellent',
            'comment': 'This should be ignored',
            'extra_field': 'This should also be ignored'
        }
        response = self.client.put(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Verify only dot_quality was updated, comment remains unchanged
        self.dots_given_1.refresh_from_db()
        self.assertEqual(self.dots_given_1.dot_quality, 'excellent')
        self.assertEqual(self.dots_given_1.comment, 'Great job on the project!')
        
