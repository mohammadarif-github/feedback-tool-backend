# user/tests/test_api.py
import json
from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.tokens import RefreshToken
from user.email_service import PasswordResetEmailService, WelcomeEmailService
from user.models import PasswordResetToken, User


class UserAPITests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        
        # Create test users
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
        
        self.target_user = User.objects.create_user(
            email='target@lexaeon.com',
            password='TargetPass123!', # nosec
            first_name='Target',
            last_name='User',
            role='team_member'
        )

    # Authentication Endpoints
    def test_login_success(self):
        """Test POST /login/ - successful login"""
        url = reverse('login')
        data = {
            'email': self.regular_user.email,
            'password': 'TestPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

    def test_login_invalid_credentials(self):
        """Test POST /login/ - invalid credentials"""
        url = reverse('login')
        data = {
            'email': self.regular_user.email,
            'password': 'wrongpassword'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_missing_fields(self):
        """Test POST /login/ - missing required fields"""
        url = reverse('login')
        data = {'email': self.regular_user.email}
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_token_refresh_success(self):
        """Test POST /token/refresh/ - successful token refresh"""
        refresh = RefreshToken.for_user(self.regular_user)
        url = reverse('token_refresh')
        data = {'refresh': str(refresh)}
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)

    def test_token_refresh_invalid_token(self):
        """Test POST /token/refresh/ - invalid refresh token"""
        url = reverse('token_refresh')
        data = {'refresh': 'invalid-token'}
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    @patch('user.views.RefreshToken')
    def test_logout_success(self, mock_refresh_token):
        """Test POST /logout/ - successful logout"""
        refresh = RefreshToken.for_user(self.regular_user)
        mock_token_instance = MagicMock()
        mock_refresh_token.return_value = mock_token_instance
        
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('logout')
        data = {'refresh': str(refresh)}
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'Logout successful')
        mock_token_instance.blacklist.assert_called_once()

    def test_logout_unauthenticated(self):
        """Test POST /logout/ - unauthenticated access"""
        url = reverse('logout')
        data = {'refresh': 'some-token'}
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_missing_token(self):
        """Test POST /logout/ - missing refresh token"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('logout')
        data = {}
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # Profile Management
    def test_get_profile_success(self):
        """Test GET /profile/ - get user profile"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('profile')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['id'], self.regular_user.id)
        self.assertEqual(response.data['email'], self.regular_user.email)
        self.assertEqual(response.data['first_name'], self.regular_user.first_name)
        self.assertEqual(response.data['last_name'], self.regular_user.last_name)
        self.assertEqual(response.data['role'], self.regular_user.role)
        self.assertIn('dots_given', response.data)
        self.assertIn('dots_received', response.data)

    def test_get_profile_unauthenticated(self):
        """Test GET /profile/ - unauthenticated access"""
        url = reverse('profile')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_update_profile_success(self):
        """Test PATCH /profile/ - update profile"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('profile')
        data = {'first_name': 'Updated', 'last_name': 'Name'}
        response = self.client.patch(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['first_name'], 'Updated')
        self.assertEqual(response.data['last_name'], 'Name')
        
        # Verify database update
        self.regular_user.refresh_from_db()
        self.assertEqual(self.regular_user.first_name, 'Updated')
        self.assertEqual(self.regular_user.last_name, 'Name')

    def test_update_profile_partial(self):
        """Test PATCH /profile/ - partial update"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('profile')
        data = {'first_name': 'OnlyFirst'}
        response = self.client.patch(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['first_name'], 'OnlyFirst')
        self.assertEqual(response.data['last_name'], self.regular_user.last_name)

    def test_update_profile_unauthenticated(self):
        """Test PATCH /profile/ - unauthenticated access"""
        url = reverse('profile')
        data = {'first_name': 'Updated'}
        response = self.client.patch(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # Password Change
    def test_change_password_success(self):
        """Test POST /change-password/ - successful password change"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('change_password')
        data = {
            'old_password': 'TestPass123!',
            'new_password': 'NewPass123!',
            'confirm_password': 'NewPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'Password changed successfully')
        
        # Verify password was changed
        self.regular_user.refresh_from_db()
        self.assertTrue(self.regular_user.check_password('NewPass123!'))

    def test_change_password_wrong_old_password(self):
        """Test POST /change-password/ - wrong old password"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('change_password')
        data = {
            'old_password': 'WrongPass123!',
            'new_password': 'NewPass123!',
            'confirm_password': 'NewPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Invalid old password', response.data['error'])

    def test_change_password_mismatch(self):
        """Test POST /change-password/ - password mismatch"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('change_password')
        data = {
            'old_password': 'TestPass123!',
            'new_password': 'NewPass123!',
            'confirm_password': 'DifferentPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_change_password_weak_password(self):
        """Test POST /change-password/ - weak password"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('change_password')
        data = {
            'old_password': 'TestPass123!',
            'new_password': '123',
            'confirm_password': '123'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_change_password_missing_fields(self):
        """Test POST /change-password/ - missing required fields"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('change_password')
        data = {'old_password': 'TestPass123!'}
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_change_password_unauthenticated(self):
        """Test POST /change-password/ - unauthenticated access"""
        url = reverse('change_password')
        data = {
            'old_password': 'TestPass123!',
            'new_password': 'NewPass123!',
            'confirm_password': 'NewPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # User List
    def test_get_all_users_success(self):
        """Test GET /all-users/ - get all users"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('all_users')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsInstance(response.data, list)
        
        # Should exclude current user
        user_ids = [user['id'] for user in response.data]
        self.assertNotIn(self.regular_user.id, user_ids)
        
        # Should include other active users
        self.assertIn(self.admin_user.id, user_ids)
        self.assertIn(self.target_user.id, user_ids)

    def test_get_all_users_unauthenticated(self):
        """Test GET /all-users/ - unauthenticated access"""
        url = reverse('all_users')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # Admin Operations
    def test_admin_get_users_success(self):
        """Test GET /admin/users/ - admin get all users"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin_user_list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsInstance(response.data, list)
        self.assertGreaterEqual(len(response.data), 3)  # All users including admin

    def test_admin_get_users_forbidden(self):
        """Test GET /admin/users/ - non-admin forbidden"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('admin_user_list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_get_users_unauthenticated(self):
        """Test GET /admin/users/ - unauthenticated access"""
        url = reverse('admin_user_list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    @patch.object(WelcomeEmailService, 'send_welcome_email', return_value=True)
    def test_admin_create_user_success(self, mock_email):
        """Test POST /admin/users/create/ - successful user creation"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin_user_create')
        data = {
            'email': 'newuser@lexaeon.com',
            'first_name': 'New',
            'last_name': 'User',
            'role': 'team_member',
            'password': 'StrongPass123!',
            'confirm_password': 'StrongPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['email'], 'newuser@lexaeon.com')
        self.assertEqual(response.data['first_name'], 'New')
        self.assertEqual(response.data['role'], 'team_member')
        
        # Verify user was created
        user = User.objects.get(email='newuser@lexaeon.com')
        self.assertTrue(user.check_password('StrongPass123!'))
        
        # Verify email was sent
        mock_email.assert_called_once()

    @patch.object(WelcomeEmailService, 'send_welcome_email', return_value=True)
    def test_admin_create_user_invalid_domain(self, mock_email):
        """Test POST /admin/users/create/ - invalid email domain"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin_user_create')
        data = {
            'email': 'newuser@gmail.com',
            'first_name': 'New',
            'last_name': 'User',
            'role': 'team_member',
            'password': 'StrongPass123!',
            'confirm_password': 'StrongPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Only lexaeon.com email addresses are allowed', str(response.data))

    @patch.object(WelcomeEmailService, 'send_welcome_email', return_value=True)
    def test_admin_create_user_duplicate_email(self, mock_email):
        """Test POST /admin/users/create/ - duplicate email"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin_user_create')
        data = {
            'email': self.regular_user.email,
            'first_name': 'New',
            'last_name': 'User',
            'role': 'team_member',
            'password': 'StrongPass123!',
            'confirm_password': 'StrongPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('user with this email already exists', str(response.data).lower())

    @patch.object(WelcomeEmailService, 'send_welcome_email', return_value=True)
    def test_admin_create_user_password_mismatch(self, mock_email):
        """Test POST /admin/users/create/ - password mismatch"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin_user_create')
        data = {
            'email': 'newuser2@lexaeon.com',
            'first_name': 'New',
            'last_name': 'User',
            'role': 'team_member',
            'password': 'StrongPass123!',
            'confirm_password': 'DifferentPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Passwords don\'t match', str(response.data))

    def test_admin_create_user_forbidden(self):
        """Test POST /admin/users/create/ - non-admin forbidden"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('admin_user_create')
        data = {
            'email': 'newuser@lexaeon.com',
            'first_name': 'New',
            'last_name': 'User',
            'role': 'team_member',
            'password': 'StrongPass123!',
            'confirm_password': 'StrongPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # Admin User Detail Operations
    def test_admin_get_user_detail_success(self):
        """Test GET /admin/users/<id>/ - get user detail"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin_user_detail', kwargs={'user_id': self.target_user.id})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['id'], self.target_user.id)
        self.assertEqual(response.data['email'], self.target_user.email)

    def test_admin_update_user_success(self):
        """Test PATCH /admin/users/<id>/ - update user"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin_user_detail', kwargs={'user_id': self.target_user.id})
        data = {'first_name': 'Updated', 'role': 'manager'}
        response = self.client.patch(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['first_name'], 'Updated')
        self.assertEqual(response.data['role'], 'manager')
        
        # Verify database update
        self.target_user.refresh_from_db()
        self.assertEqual(self.target_user.first_name, 'Updated')
        self.assertEqual(self.target_user.role, 'manager')

    def test_admin_delete_user_success(self):
        """Test DELETE /admin/users/<id>/ - delete user"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin_user_detail', kwargs={'user_id': self.target_user.id})
        user_email = self.target_user.email
        
        response = self.client.delete(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn(f'User {user_email} deleted successfully', response.data['message'])
        self.assertFalse(User.objects.filter(id=self.target_user.id).exists())

    def test_admin_user_detail_not_found(self):
        """Test /admin/users/<id>/ - user not found"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin_user_detail', kwargs={'user_id': 99999})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn('User not found', response.data['error'])

    def test_admin_user_detail_forbidden(self):
        """Test /admin/users/<id>/ - non-admin forbidden"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('admin_user_detail', kwargs={'user_id': self.target_user.id})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # Admin Password Reset
    def test_admin_reset_password_success(self):
        """Test POST /admin/users/<id>/reset-password/ - successful password reset"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin_reset_password', kwargs={'user_id': self.target_user.id})
        data = {
            'new_password': 'NewStrongPass123!',
            'confirm_password': 'NewStrongPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'Password reset successfully')
        
        # Verify password was changed
        self.target_user.refresh_from_db()
        self.assertTrue(self.target_user.check_password('NewStrongPass123!'))

    def test_admin_reset_password_mismatch(self):
        """Test POST /admin/users/<id>/reset-password/ - password mismatch"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin_reset_password', kwargs={'user_id': self.target_user.id})
        data = {
            'new_password': 'NewStrongPass123!',
            'confirm_password': 'DifferentPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_reset_password_weak_password(self):
        """Test POST /admin/users/<id>/reset-password/ - weak password"""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('admin_reset_password', kwargs={'user_id': self.target_user.id})
        data = {
            'new_password': '123',
            'confirm_password': '123'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_reset_password_forbidden(self):
        """Test POST /admin/users/<id>/reset-password/ - non-admin forbidden"""
        self.client.force_authenticate(user=self.regular_user)
        url = reverse('admin_reset_password', kwargs={'user_id': self.target_user.id})
        data = {
            'new_password': 'NewStrongPass123!',
            'confirm_password': 'NewStrongPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # Password Reset Flow
    @patch.object(PasswordResetEmailService, 'send_reset_email', return_value=True)
    def test_forgot_password_existing_user(self, mock_email):
        """Test POST /auth/forget-password/ - existing user"""
        url = reverse('forget_password')
        data = {'email': self.regular_user.email}
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'Password reset email sent')
        
        # Verify reset token was created
        self.assertTrue(PasswordResetToken.objects.filter(user=self.regular_user).exists())
        mock_email.assert_called_once()

    def test_forgot_password_non_existing_user(self):
        """Test POST /auth/forget-password/ - non-existing user (security)"""
        url = reverse('forget_password')
        data = {'email': 'nonexistent@example.com'}
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'Password reset email sent')

    def test_forgot_password_invalid_email(self):
        """Test POST /auth/forget-password/ - invalid email format"""
        url = reverse('forget_password')
        data = {'email': 'invalid-email'}
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch.object(PasswordResetEmailService, 'send_reset_email', return_value=False)
    def test_forgot_password_email_failure(self, mock_email):
        """Test POST /auth/forget-password/ - email service failure"""
        url = reverse('forget_password')
        data = {'email': self.regular_user.email}
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertIn('Failed to send email', response.data['error'])

    def test_reset_password_success(self):
        """Test POST /auth/reset-password/ - successful password reset"""
        # Create reset token
        reset_token = PasswordResetToken.objects.create(
            user=self.regular_user,
            token='valid-reset-token-123' # nosec
        )
        
        url = reverse('reset_password')
        data = {
            'token': reset_token.token,
            'email': self.regular_user.email,
            'new_password': 'NewStrongPass123!',
            'confirm_password': 'NewStrongPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'Password reset successfully')
        
        # Verify password was changed
        self.regular_user.refresh_from_db()
        self.assertTrue(self.regular_user.check_password('NewStrongPass123!'))
        
        # Verify token was marked as used
        reset_token.refresh_from_db()
        self.assertTrue(reset_token.is_used)

    def test_reset_password_invalid_token(self):
        """Test POST /auth/reset-password/ - invalid token"""
        url = reverse('reset_password')
        data = {
            'token': 'invalid-token',
            'email': self.regular_user.email,
            'new_password': 'NewStrongPass123!',
            'confirm_password': 'NewStrongPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Invalid token or email', response.data['error'])

    def test_reset_password_expired_token(self):
        """Test POST /auth/reset-password/ - expired token"""
        # Create expired token
        reset_token = PasswordResetToken.objects.create(
            user=self.regular_user,
            token='expired-token-123' # nosec
        )
        # Set expires_at to past time to make it expired
        reset_token.expires_at = timezone.now() - timedelta(hours=1)
        reset_token.save()
        
        url = reverse('reset_password')
        data = {
            'token': reset_token.token,
            'email': self.regular_user.email,
            'new_password': 'NewStrongPass123!',
            'confirm_password': 'NewStrongPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Token is expired or invalid', response.data['error'])

    def test_reset_password_used_token(self):
        """Test POST /auth/reset-password/ - already used token"""
        reset_token = PasswordResetToken.objects.create(
            user=self.regular_user,
            token='used-token-123', # nosec
            is_used=True
        )
        
        url = reverse('reset_password')
        data = {
            'token': reset_token.token,
            'email': self.regular_user.email,
            'new_password': 'NewStrongPass123!',
            'confirm_password': 'NewStrongPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Token is expired or invalid', response.data['error'])

    def test_reset_password_mismatch(self):
        """Test POST /auth/reset-password/ - password mismatch"""
        reset_token = PasswordResetToken.objects.create(
            user=self.regular_user,
            token='valid-token-123' # nosec
        )
        
        url = reverse('reset_password')
        data = {
            'token': reset_token.token,
            'email': self.regular_user.email,
            'new_password': 'NewStrongPass123!',
            'confirm_password': 'DifferentPass123!'
        }
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_reset_password_missing_fields(self):
        """Test POST /auth/reset-password/ - missing required fields"""
        url = reverse('reset_password')
        data = {'token': 'some-token'}
        response = self.client.post(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # Admin Protection Tests
    def test_cannot_deactivate_last_admin(self):
        """Test that the last admin cannot deactivate themselves"""
        # Make admin_user the only admin
        self.client.force_authenticate(user=self.admin_user)
        
        # Try to deactivate self
        url = reverse('profile')
        data = {'is_active': False}
        response = self.client.patch(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        # The error could be in either direct error or serializer validation
        if 'error' in response.data:
            self.assertIn('Cannot deactivate/delete the last admin user', response.data['error'])
        elif 'is_active' in response.data:
            self.assertIn('Cannot deactivate/delete the last admin user', str(response.data['is_active']))
        else:
            # Check if it's in any field of the response
            self.assertIn('Cannot deactivate/delete the last admin user', str(response.data))
        
        # Verify user is still active
        self.admin_user.refresh_from_db()
        self.assertTrue(self.admin_user.is_active)

    def test_can_deactivate_admin_when_multiple_exist(self):
        """Test that admin can deactivate themselves when other admins exist"""
        # Create another admin
        admin2 = User.objects.create_user(
            email='admin2@lexaeon.com',
            password='Admin2Pass123!', # nosec
            first_name='Admin2',
            last_name='User',
            role='admin'
        )
        
        self.client.force_authenticate(user=self.admin_user)
        
        # Try to deactivate self - should work now
        url = reverse('profile')
        data = {'is_active': False}
        response = self.client.patch(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Note: UserProfileSerializer doesn't include is_active field
        # so we check the database directly
        self.admin_user.refresh_from_db()
        self.assertFalse(self.admin_user.is_active)

    def test_cannot_delete_last_admin(self):
        """Test that the last admin cannot be deleted"""
        self.client.force_authenticate(user=self.admin_user)
        
        # Try to delete the only admin
        url = reverse('admin_user_detail', kwargs={'user_id': self.admin_user.id})
        response = self.client.delete(url)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Cannot deactivate/delete the last admin user', response.data['error'])
        
        # Verify admin still exists
        self.assertTrue(User.objects.filter(id=self.admin_user.id).exists())

    def test_cannot_change_last_admin_role(self):
        """Test that the last admin's role cannot be changed"""
        self.client.force_authenticate(user=self.admin_user)
        
        # Try to change role of only admin
        url = reverse('admin_user_detail', kwargs={'user_id': self.admin_user.id})
        data = {'role': 'manager'}
        response = self.client.patch(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Cannot change role of the last admin user', str(response.data))
        
        # Verify role unchanged
        self.admin_user.refresh_from_db()
        self.assertEqual(self.admin_user.role, 'admin')

    def test_can_change_admin_role_when_multiple_exist(self):
        """Test that admin role can be changed when other admins exist"""
        # Create another admin
        admin2 = User.objects.create_user(
            email='admin2@lexaeon.com',
            password='Admin2Pass123!', # nosec
            first_name='Admin2',
            last_name='User',
            role='admin'
        )
        
        self.client.force_authenticate(user=admin2)
        
        # Try to change role of first admin - should work now
        url = reverse('admin_user_detail', kwargs={'user_id': self.admin_user.id})
        data = {'role': 'manager'}
        response = self.client.patch(url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['role'], 'manager')
        
        # Verify role was changed
        self.admin_user.refresh_from_db()
        self.assertEqual(self.admin_user.role, 'manager')