from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from dots.models import (DotsCategory, DotsDetails, DotsGiven, DotsLabel,
                         DotType)
from dots.tasks import (check_inactive_dot_givers, find_inactive_dot_givers,
                        get_accountability_dot_config, get_system_user,
                        give_accountability_dots)
from user.models import User


class AccountabilityTasksTests(TestCase):
    def setUp(self):
        # Create system user
        self.system_user = User.objects.create_user(
            email='dotbot@lexaon.com',
            password='SystemPass123!', # nosec
            first_name='Dot',
            last_name='Bot',
            role='system'
        )
        
        # Create a receiver user for dots (needed for DotsGiven records)
        self.receiver = User.objects.create_user(
            email='receiver@lexaeon.com',
            password='TestPass123!', # nosec
            first_name='Receiver',
            last_name='User',
            role='admin'  # Changed to admin to exclude from inactive checks
        )
        
        # Create regular users
        self.active_user = User.objects.create_user(
            email='active@lexaeon.com',
            password='TestPass123!', # nosec
            first_name='Active',
            last_name='User',
            role='team_member'
        )
        
        self.inactive_user = User.objects.create_user(
            email='inactive@lexaeon.com',
            password='TestPass123!', # nosec
            first_name='Inactive',
            last_name='User',
            role='team_member'
        )
        
        self.never_gave_dots_user = User.objects.create_user(
            email='newbie@lexaeon.com',
            password='TestPass123!', # nosec
            first_name='New',
            last_name='User',
            role='team_member'
        )
        
        # Create DotsGiven records to simulate activity
        # Active user gave dots 2 days ago
        active_dots = DotsGiven.objects.create(
            giver=self.active_user,
            receiver=self.receiver,
            comment="Recent dots"
        )
        # Update timestamp after creation (auto_now_add ignores passed values)
        DotsGiven.objects.filter(id=active_dots.id).update(
            created_at=timezone.now() - timedelta(days=2)
        )
        
        # Inactive user gave dots 10 days ago
        inactive_dots = DotsGiven.objects.create(
            giver=self.inactive_user,
            receiver=self.receiver,
            comment="Old dots"
        )
        DotsGiven.objects.filter(id=inactive_dots.id).update(
            created_at=timezone.now() - timedelta(days=10)
        )
        
        # never_gave_dots_user has no DotsGiven records
        
        # Create required data for accountability dots
        category = DotsCategory.objects.create(name='Accountability')
        self.loop_type = DotType.objects.create(type='loop')
        
        # Create required labels
        label_names = [
            "Held oneself accountable",
            "Maintained high standards", 
            "Lived in reality",
            "Displayed good work habits"
        ]
        
        self.labels = []
        for name in label_names:
            label = DotsLabel.objects.create(category=category, label=name)
            self.labels.append(label)

    def test_get_system_user_success(self):
        """Test getting system user successfully"""
        result = get_system_user()
        self.assertEqual(result, self.system_user)
        self.assertEqual(result.role, 'system')

    def test_get_system_user_not_found(self):
        """Test when system user doesn't exist"""
        self.system_user.delete()
        result = get_system_user()
        self.assertIsNone(result)

    @patch('dots.tasks.get_business_days_ago')
    def test_find_inactive_dot_givers_success(self, mock_business_days):
        """Test finding inactive users successfully"""
        # Mock business days calculation to 4 days ago
        mock_business_days.return_value = timezone.now() - timedelta(days=4)
        
        result = find_inactive_dot_givers(business_days=4)
        
        # Should find inactive_user and never_gave_dots_user, but not active_user
        user_emails = [user.email for user in result]
        
        # Check that the expected users are included
        self.assertIn(self.inactive_user.email, user_emails)
        self.assertIn(self.never_gave_dots_user.email, user_emails)
        
        # Check that the expected users are excluded
        self.assertNotIn(self.active_user.email, user_emails)
        self.assertNotIn(self.receiver.email, user_emails)  # admin, excluded
        self.assertNotIn(self.system_user.email, user_emails)  # system, excluded
        
        # Since we only created these specific users in our test, we should have exactly 2
        # But let's be more flexible and just check that we have at least the expected ones
        expected_users = {self.inactive_user.email, self.never_gave_dots_user.email}
        found_users = set(user_emails)
        
        # The found users should include all expected users
        self.assertTrue(expected_users.issubset(found_users), 
                       f"Expected users {expected_users} not found in {found_users}")
        
        # Filter out any users that aren't our test users to see if there are extras
        our_test_users = {self.system_user.email, self.receiver.email, self.active_user.email, 
                         self.inactive_user.email, self.never_gave_dots_user.email}
        extra_users = found_users - our_test_users
        
        # If there are extra users, this might indicate a test isolation issue
        if extra_users:
            self.fail(f"Found unexpected users in result: {extra_users}")
        
        # Since we controlled all the test data, we should have exactly 2 users
        self.assertEqual(len(result), 2)

    @patch('dots.tasks.get_business_days_ago')
    def test_find_inactive_dot_givers_with_recent_system_dots(self, mock_business_days):
        """Test excluding users who recently received system dots"""
        mock_business_days.return_value = timezone.now() - timedelta(days=4)
        
        # Give system dots to inactive_user recently (within last 4 days)
        system_dots = DotsGiven.objects.create(
            giver=self.system_user,
            receiver=self.inactive_user,
            comment="Recent system dots"
        )
        # Update timestamp to 1 day ago
        DotsGiven.objects.filter(id=system_dots.id).update(
            created_at=timezone.now() - timedelta(days=1)
        )
        
        result = find_inactive_dot_givers(business_days=4)
        
        # Should only find never_gave_dots_user, inactive_user excluded due to recent system dots
        user_emails = [user.email for user in result]
        
        # Check that never_gave_dots_user is included
        self.assertIn(self.never_gave_dots_user.email, user_emails)
        
        # Check that inactive_user is excluded due to recent system dots
        self.assertNotIn(self.inactive_user.email, user_emails)
        
        # Check that other expected users are excluded
        self.assertNotIn(self.active_user.email, user_emails)
        self.assertNotIn(self.receiver.email, user_emails)
        self.assertNotIn(self.system_user.email, user_emails)
        
        # Check for unexpected users
        our_test_users = {self.system_user.email, self.receiver.email, self.active_user.email, 
                         self.inactive_user.email, self.never_gave_dots_user.email}
        found_users = set(user_emails)
        extra_users = found_users - our_test_users
        
        # If there are extra users, this might indicate a test isolation issue
        if extra_users:
            self.fail(f"Found unexpected users in result: {extra_users}")
        
        # We should have exactly 1 user (never_gave_dots_user)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].email, self.never_gave_dots_user.email)

    def test_get_accountability_dot_config_success(self):
        """Test getting accountability dot configuration successfully"""
        result = get_accountability_dot_config()
        
        self.assertIsNotNone(result)
        self.assertEqual(result['labels'].count(), 4)
        self.assertEqual(result['dot_type'], self.loop_type)
        self.assertIn("pattern of not contributing", result['comment'])

    def test_get_accountability_dot_config_missing_labels(self):
        """Test when required labels don't exist"""
        # Delete one label
        self.labels[0].delete()
        
        result = get_accountability_dot_config()
        self.assertIsNone(result)

    def test_get_accountability_dot_config_missing_dot_type(self):
        """Test when loop dot type doesn't exist"""
        self.loop_type.delete()
        
        result = get_accountability_dot_config()
        self.assertIsNone(result)

    def test_give_accountability_dots_success(self):
        """Test giving accountability dots to users successfully"""
        config = get_accountability_dot_config()
        inactive_users = [self.inactive_user, self.never_gave_dots_user]
        
        result = give_accountability_dots(self.system_user, inactive_users, config)
        
        # Check results
        self.assertEqual(result['users_processed'], 2)
        self.assertEqual(result['total_dots_created'], 8)  # 4 dots per user * 2 users
        self.assertEqual(len(result['successful_dots']), 2)
        self.assertEqual(len(result['failed_dots']), 0)
        
        # Verify dots were created in database
        dots_given = DotsGiven.objects.filter(giver=self.system_user)
        self.assertEqual(dots_given.count(), 2)
        
        # Verify each dots record has 4 details
        for dot in dots_given:
            details = DotsDetails.objects.filter(dot=dot)
            self.assertEqual(details.count(), 4)

    def test_give_accountability_dots_partial_failure(self):
        """Test when some users fail to receive dots"""
        config = get_accountability_dot_config()
        
        # Create a user that will cause a failure during processing
        failing_user = User.objects.create_user(
            email='failing@lexaeon.com',
            password='TestPass123!', # nosec
            first_name='Failing',
            last_name='User',
            role='team_member'
        )
        
        inactive_users = [self.inactive_user, failing_user]
        
        # Mock DotsDetails.objects.create to fail for the second user
        original_create = DotsDetails.objects.create
        call_count = 0
        
        def mock_create_side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            # Fail on the 5th call (second user's first DotsDetails creation)
            if call_count == 5:
                raise Exception("Simulated database error")
            return original_create(*args, **kwargs)
        
        with patch('dots.tasks.DotsDetails.objects.create', side_effect=mock_create_side_effect):
            result = give_accountability_dots(self.system_user, inactive_users, config)
        
        # Should have 1 success and 1 failure
        self.assertEqual(result['users_processed'], 1)
        self.assertEqual(len(result['successful_dots']), 1)
        self.assertEqual(len(result['failed_dots']), 1)
        self.assertEqual(result['failed_dots'][0]['user_email'], failing_user.email)

    @patch('dots.tasks.find_inactive_dot_givers')
    @patch('dots.tasks.get_system_user')
    @patch('dots.tasks.get_accountability_dot_config')
    @patch('dots.tasks.give_accountability_dots')
    def test_check_inactive_dot_givers_full_success(self, mock_give_dots, mock_config, mock_system_user, mock_find_users):
        """Test the main Celery task with all components working"""
        # Setup mocks
        mock_system_user.return_value = self.system_user
        mock_find_users.return_value = [self.inactive_user]
        mock_config.return_value = {
            'labels': self.labels,
            'dot_type': self.loop_type,
            'comment': "Test comment"
        }
        mock_give_dots.return_value = {
            'users_processed': 1,
            'successful_dots': [{'user_id': self.inactive_user.id}],
            'failed_dots': [],
            'total_dots_created': 4
        }
        
        # Execute task
        result = check_inactive_dot_givers(business_days=4)
        
        # Verify calls and result
        mock_find_users.assert_called_once_with(4)
        mock_give_dots.assert_called_once()
        self.assertEqual(result['users_processed'], 1)

    @patch('dots.tasks.get_system_user')
    def test_check_inactive_dot_givers_no_system_user(self, mock_system_user):
        """Test when system user is missing"""
        mock_system_user.return_value = None
        
        result = check_inactive_dot_givers(business_days=4)
        
        self.assertIn('error', result)
        self.assertEqual(result['error'], 'System user not found')

    @patch('dots.tasks.find_inactive_dot_givers')
    @patch('dots.tasks.get_system_user')
    def test_check_inactive_dot_givers_no_inactive_users(self, mock_system_user, mock_find_users):
        """Test when no inactive users are found"""
        mock_system_user.return_value = self.system_user
        mock_find_users.return_value = []
        
        result = check_inactive_dot_givers(business_days=4)
        
        self.assertEqual(result['message'], 'No inactive users found')
        self.assertEqual(result['users_processed'], 0)
        self.assertEqual(result['business_days'], 4)

    @patch('dots.tasks.find_inactive_dot_givers')
    @patch('dots.tasks.get_system_user')
    @patch('dots.tasks.get_accountability_dot_config')
    def test_check_inactive_dot_givers_config_unavailable(self, mock_config, mock_system_user, mock_find_users):
        """Test when dot configuration is unavailable"""
        mock_system_user.return_value = self.system_user
        mock_find_users.return_value = [self.inactive_user]
        mock_config.return_value = None
        
        result = check_inactive_dot_givers(business_days=4)
        
        self.assertIn('error', result)
        self.assertEqual(result['error'], 'Dot configuration not available')