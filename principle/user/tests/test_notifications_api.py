# Add these imports at the top of your test_user_api.py file
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from dots.models import (DotsCategory, DotsDetails, DotsGiven, DotsLabel,
                         DotType)
from rest_framework import status
from rest_framework.test import APIClient, APITestCase
from user.models import Notification, User


class NotificationAPITests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        
        # Create test users with strong passwords
        self.user = User.objects.create_user(
            email='user@lexaeon.com',
            password='TestPass123!', # nosec
            first_name='John',
            last_name='Doe',
            role='team_member'
        )
        
        self.giver_user = User.objects.create_user(
            email='giver@lexaeon.com',
            password='TestPass123!', # nosec
            first_name='Alice',
            last_name='Smith',
            role='team_member'
        )
        
        self.other_user = User.objects.create_user(
            email='other@lexaeon.com',
            password='TestPass123!', # nosec
            first_name='Bob',
            last_name='Johnson',
            role='team_member'
        )
        
        # Create dot types
        self.thumbs_up_type = DotType.objects.create(type='thumbs_up')
        self.ok_type = DotType.objects.create(type='ok')
        self.loop_type = DotType.objects.create(type='loop')
        
        # Create dots categories (REQUIRED)
        self.category_1 = DotsCategory.objects.create(name='Performance')
        self.category_2 = DotsCategory.objects.create(name='Teamwork')
        
        # Create dots labels (now with categories)
        self.label_1 = DotsLabel.objects.create(
            category=self.category_1,
            label='Great work'
        )
        self.label_2 = DotsLabel.objects.create(
            category=self.category_2,
            label='Team player'
        )
        
        # Create dots given instances (signals will automatically create notifications)
        self.dots_given = DotsGiven.objects.create(
            giver=self.giver_user,
            receiver=self.user,
            comment='Great work on the project!'
        )
        
        # Create dot details
        self.dot_detail_1 = DotsDetails.objects.create(
            dot=self.dots_given,
            label=self.label_1,
            dot_type=self.thumbs_up_type
        )
        self.dot_detail_2 = DotsDetails.objects.create(
            dot=self.dots_given,
            label=self.label_2,
            dot_type=self.ok_type
        )
        
        # Create another dots_given for second notification (signal creates notification)
        self.dots_given_2 = DotsGiven.objects.create(
            giver=self.giver_user,
            receiver=self.user,
            comment='Another great contribution!'
        )
        
        # Get the automatically created notifications
        self.unread_notification_1 = Notification.objects.get(
            dots_given=self.dots_given,
            recipient=self.user
        )
        self.unread_notification_2 = Notification.objects.get(
            dots_given=self.dots_given_2,
            recipient=self.user
        )
        
        # Create a read notification manually (this one won't trigger signal)
        self.read_notification = Notification.objects.create(
            recipient=self.user,
            dots_given=self.dots_given,
            is_read=True
        )
        
        # Create notification for other user (should not appear in results)
        self.other_dots_given = DotsGiven.objects.create(
            giver=self.giver_user,
            receiver=self.other_user,
            comment='Work for other user'
        )
        
        # Get the automatically created notification for other user
        self.other_user_notification = Notification.objects.get(
            dots_given=self.other_dots_given,
            recipient=self.other_user
        )

    def test_get_notifications_success(self):
        """Test GET /notifications/ - successful notification retrieval"""
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Check response structure
        self.assertIn('unread_count', response.data)
        self.assertIn('notifications', response.data)
        
        # Check unread count (should be 2 unread notifications)
        self.assertEqual(response.data['unread_count'], 2)
        
        # Check notifications array
        notifications = response.data['notifications']
        self.assertEqual(len(notifications), 2)
        
        # Check notification structure
        notification = notifications[0]
        expected_fields = {'id', 'message', 'time_ago', 'is_read', 'giver_name', 'dot_counts'}
        self.assertEqual(set(notification.keys()), expected_fields)
        
        # Check values
        self.assertFalse(notification['is_read'])
        self.assertEqual(notification['giver_name'], 'Alice')
        self.assertIn('dotted you', notification['message'])
        
        # Check dot counts structure
        dot_counts = notification['dot_counts']
        self.assertIn('thumbs_up', dot_counts)
        self.assertIn('ok', dot_counts)
        self.assertIn('loop', dot_counts)

    def test_get_notifications_unauthenticated(self):
        """Test GET /notifications/ - unauthenticated access"""
        url = reverse('notification-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_get_notifications_empty(self):
        """Test GET /notifications/ - no unread notifications"""
        # Mark all notifications as read
        Notification.objects.filter(recipient=self.user).update(is_read=True)
        
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['unread_count'], 0)
        self.assertEqual(len(response.data['notifications']), 0)

    def test_get_notifications_only_unread(self):
        """Test GET /notifications/ - only returns unread notifications"""
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Should only return unread notifications (2), not the read one
        self.assertEqual(response.data['unread_count'], 2)
        self.assertEqual(len(response.data['notifications']), 2)
        
        # All returned notifications should be unread
        for notification in response.data['notifications']:
            self.assertFalse(notification['is_read'])

    def test_get_notifications_user_isolation(self):
        """Test GET /notifications/ - only returns current user's notifications"""
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Should not include other user's notifications
        notification_ids = [n['id'] for n in response.data['notifications']]
        self.assertNotIn(self.other_user_notification.id, notification_ids)

    def test_get_notifications_ordering(self):
        """Test GET /notifications/ - notifications ordered by created_at desc"""
        # Create notification with specific timestamps
        older_dots_given = DotsGiven.objects.create(
            giver=self.giver_user,
            receiver=self.user,
            comment='Older work'
        )
        
        older_notification = Notification.objects.create(
            recipient=self.user,
            dots_given=older_dots_given,
            is_read=False
        )
        older_notification.created_at = timezone.now() - timedelta(hours=2)
        older_notification.save()
        
        newer_dots_given = DotsGiven.objects.create(
            giver=self.giver_user,
            receiver=self.user,
            comment='Newer work'
        )
        
        newer_notification = Notification.objects.create(
            recipient=self.user,
            dots_given=newer_dots_given,
            is_read=False
        )
        
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # First notification should be the newest
        notifications = response.data['notifications']
        self.assertEqual(notifications[0]['id'], newer_notification.id)

    def test_get_notifications_giver_name_logic(self):
        """Test notification giver name logic"""
        # Test with user having first name
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        notification = response.data['notifications'][0]
        self.assertEqual(notification['giver_name'], 'Alice')
        
        # Test with user having no first name (should use email prefix)
        self.giver_user.first_name = ''
        self.giver_user.save()
        
        response = self.client.get(url)
        notification = response.data['notifications'][0]
        self.assertEqual(notification['giver_name'], 'giver')  # From giver@lexaeon.com

    def test_get_notifications_no_dots_given(self):
        """Test notification without associated dots_given"""
        # Create notification without dots_given
        no_dots_notification = Notification.objects.create(
            recipient=self.user,
            is_read=False
        )
        
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Find the notification without dots_given
        system_notification = None
        for notification in response.data['notifications']:
            if notification['id'] == no_dots_notification.id:
                system_notification = notification
                break
        
        self.assertIsNotNone(system_notification)
        self.assertEqual(system_notification['giver_name'], 'Unknown')
        self.assertEqual(system_notification['dot_counts']['thumbs_up'], 0)
        self.assertEqual(system_notification['dot_counts']['ok'], 0)
        self.assertEqual(system_notification['dot_counts']['loop'], 0)

    # Mark All Read API Tests
    def test_mark_all_notifications_read_success(self):
        """Test POST /notifications/mark-all-read/ - successful mark all as read"""
        self.client.force_authenticate(user=self.user)
        url = reverse('mark-all-notifications-read')
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Check response structure
        self.assertIn('message', response.data)
        self.assertIn('marked_count', response.data)
        
        # Should have marked 2 unread notifications
        self.assertEqual(response.data['marked_count'], 2)
        self.assertIn('Successfully marked 2 notifications as read', response.data['message'])
        
        # Verify notifications are actually marked as read in database
        unread_count = Notification.objects.filter(recipient=self.user, is_read=False).count()
        self.assertEqual(unread_count, 0)
        
        read_count = Notification.objects.filter(recipient=self.user, is_read=True).count()
        self.assertEqual(read_count, 3)  # 2 newly marked + 1 already read

    def test_mark_all_notifications_read_unauthenticated(self):
        """Test POST /notifications/mark-all-read/ - unauthenticated access"""
        url = reverse('mark-all-notifications-read')
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_mark_all_notifications_read_no_unread(self):
        """Test POST /notifications/mark-all-read/ - no unread notifications"""
        # Mark all notifications as read first
        Notification.objects.filter(recipient=self.user).update(is_read=True)
        
        self.client.force_authenticate(user=self.user)
        url = reverse('mark-all-notifications-read')
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['marked_count'], 0)
        self.assertIn('Successfully marked 0 notifications as read', response.data['message'])

    def test_mark_all_notifications_read_user_isolation(self):
        """Test POST /notifications/mark-all-read/ - only affects current user's notifications"""
        # Verify other user has unread notification before
        self.assertTrue(Notification.objects.filter(
            recipient=self.other_user, 
            is_read=False
        ).exists())
        
        self.client.force_authenticate(user=self.user)
        url = reverse('mark-all-notifications-read')
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['marked_count'], 2)
        
        # Verify other user's notifications are not affected
        other_user_unread = Notification.objects.filter(
            recipient=self.other_user, 
            is_read=False
        ).count()
        self.assertEqual(other_user_unread, 1)  # Should still be unread

    def test_mark_all_notifications_read_twice(self):
        """Test POST /notifications/mark-all-read/ - calling twice should mark 0 second time"""
        self.client.force_authenticate(user=self.user)
        url = reverse('mark-all-notifications-read')
        
        # First call
        response1 = self.client.post(url)
        self.assertEqual(response1.status_code, status.HTTP_200_OK)
        self.assertEqual(response1.data['marked_count'], 2)
        
        # Second call
        response2 = self.client.post(url)
        self.assertEqual(response2.status_code, status.HTTP_200_OK)
        self.assertEqual(response2.data['marked_count'], 0)

    def test_notification_api_with_different_dot_counts(self):
        """Test notification API with various dot type combinations"""
        # Create another dots_given with different dot types
        dots_given_3 = DotsGiven.objects.create(
            giver=self.giver_user,
            receiver=self.user,
            comment='Another great contribution!'
        )
        
        # Add multiple dots of same type
        DotsDetails.objects.create(
            dot=dots_given_3, 
            label=self.label_1,
            dot_type=self.thumbs_up_type
        )
        DotsDetails.objects.create(
            dot=dots_given_3, 
            label=self.label_2,
            dot_type=self.thumbs_up_type
        )
        DotsDetails.objects.create(
            dot=dots_given_3, 
            label=self.label_1,
            dot_type=self.loop_type
        )
        
        notification_3 = Notification.objects.get(
            recipient=self.user,
            dots_given=dots_given_3
        )
        
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Find notification with the new dots_given
        target_notification = None
        for notification in response.data['notifications']:
            if notification['id'] == notification_3.id:
                target_notification = notification
                break
        
        self.assertIsNotNone(target_notification)
        dot_counts = target_notification['dot_counts']
        self.assertEqual(dot_counts['thumbs_up'], 2)
        self.assertEqual(dot_counts['ok'], 0)
        self.assertEqual(dot_counts['loop'], 1)

    def test_notification_message_format(self):
        """Test notification message formatting"""
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        for notification in response.data['notifications']:
            self.assertIn('dotted you', notification['message'])
            self.assertTrue(notification['message'].startswith('Alice dotted you'))

    def test_notification_signal_creation(self):
        """Test that notifications are created automatically when DotsGiven is created"""
        initial_notification_count = Notification.objects.filter(recipient=self.user).count()
        
        # Create new DotsGiven - should trigger signal
        new_dots_given = DotsGiven.objects.create(
            giver=self.giver_user,
            receiver=self.user,
            comment='Signal test work'
        )
        
        # Verify notification was created automatically
        final_notification_count = Notification.objects.filter(recipient=self.user).count()
        self.assertEqual(final_notification_count, initial_notification_count + 1)
        
        # Verify the notification is linked to the correct DotsGiven
        new_notification = Notification.objects.filter(
            recipient=self.user,
            dots_given=new_dots_given
        ).first()
        
        self.assertIsNotNone(new_notification)
        self.assertFalse(new_notification.is_read)
        self.assertEqual(new_notification.recipient, self.user)

    def test_notification_string_representation(self):
        """Test notification model string representation"""
        notification_str = str(self.unread_notification_1)
        expected_str = f"Notification for {self.user.email}"
        self.assertEqual(notification_str, expected_str)
        
        # Test notification without dots_given
        no_dots_notification = Notification.objects.create(
            recipient=self.user,
            is_read=False
        )
        self.assertEqual(str(no_dots_notification), "Notification for Unknown")