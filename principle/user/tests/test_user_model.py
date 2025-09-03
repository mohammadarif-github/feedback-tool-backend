# user/tests.py
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase

User = get_user_model()

class UserModelTest(TestCase):
    
    def test_create_user_with_email(self):
        """Test creating a user with email"""
        email = 'test@example.com'
        password = 'testpass123' #nosec
        user = User.objects.create_user(
            email=email,
            password=password
        )
        
        self.assertEqual(user.email, email)
        self.assertTrue(user.check_password(password))
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        
    def test_create_user_without_email_raises_error(self):
        """Test creating user without email raises ValueError"""
        with self.assertRaises(ValueError):
            User.objects.create_user(
                email='',
                password='testpass123' #nosec
            )
            
    def test_create_user_with_default_values(self):
        """Test user creation with default field values"""
        user = User.objects.create_user(
            email='test@example.com',
            password='testpass123' #nosec
        )
        
        self.assertEqual(user.role, 'team_member')
        self.assertEqual(user.dots_given, 0)
        self.assertEqual(user.dots_received, 0)
        self.assertFalse(user.is_google_user)
        self.assertIsNone(user.google_id)
        
    def test_create_superuser(self):
        """Test creating a superuser"""
        email = 'admin@example.com' 
        password = 'adminpass123' #nosec
        user = User.objects.create_superuser(
            email=email,
            password=password
        )
        
        self.assertEqual(user.email, email)
        self.assertTrue(user.check_password(password))
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        
    def test_user_string_representation(self):
        """Test string representation of user"""
        email = 'test@example.com'
        user = User.objects.create_user(
            email=email,
            password='testpass123' #nosec
        )
        
        self.assertEqual(str(user), email)
        
    def test_email_unique_constraint(self):
        """Test that email must be unique"""
        email = 'test@example.com'
        
        User.objects.create_user(
            email=email,
            password='testpass123' #nosec
        )
        
        with self.assertRaises(IntegrityError):
            User.objects.create_user(
                email=email,  # Same email
                password='anotherpass123' #nosec
            )
            
    def test_google_id_unique_constraint(self):
        """Test that google_id must be unique when not null"""
        google_id = 'google123456'
        
        User.objects.create_user(
            email='user1@example.com',
            password='testpass123', #nosec
            google_id=google_id,
            is_google_user=True
        )
        
        with self.assertRaises(IntegrityError):
            User.objects.create_user(
                email='user2@example.com',
                password='testpass123', #nosec
                google_id=google_id,  # Same google_id
                is_google_user=True
            )
            
    def test_multiple_users_with_null_google_id(self):
        """Test that multiple users can have null google_id"""
        user1 = User.objects.create_user(
            email='user1@example.com',
            password='testpass123' #nosec
        )
        
        user2 = User.objects.create_user(
            email='user2@example.com',
            password='testpass123' #nosec
        )
        
        self.assertIsNone(user1.google_id)
        self.assertIsNone(user2.google_id)
        
    def test_user_role_choices(self):
        """Test role field choices"""
        # Test default role
        user = User.objects.create_user(
            email='test@example.com',
            password='testpass123' #nosec
        )
        self.assertEqual(user.role, 'team_member')
        
        # Test manager role
        manager = User.objects.create_user(
            email='manager@example.com',
            password='testpass123', #nosec
            role='manager'
        )
        self.assertEqual(manager.role, 'manager')
        
        # Test admin role
        admin_user = User.objects.create_user(
            email='admin@example.com',
            password='testpass123', #nosec
            role='admin'
        )
        self.assertEqual(admin_user.role, 'admin')
        
    def test_google_user_creation(self):
        """Test creating a Google OAuth user"""
        user = User.objects.create_user(
            email='googleuser@example.com',
            password=None,  #nosec
            first_name='Google',
            last_name='User',
            google_id='google789',
            is_google_user=True
        )
        
        self.assertTrue(user.is_google_user)
        self.assertEqual(user.google_id, 'google789')
        self.assertEqual(user.first_name, 'Google')
        self.assertEqual(user.last_name, 'User')
        
    def test_user_full_name_property(self):
        """Test if we add a full_name property later"""
        user = User.objects.create_user(
            email='test@example.com',
            password='testpass123', #nosec
            first_name='John',
            last_name='Doe'
        )
        
        # If you add a full_name property to the model later:
        # self.assertEqual(user.full_name, 'John Doe')
        
    def test_username_field_is_email(self):
        """Test that USERNAME_FIELD is set to email"""
        self.assertEqual(User.USERNAME_FIELD, 'email')
        
    def test_required_fields_empty(self):
        """Test that REQUIRED_FIELDS is empty"""
        self.assertEqual(User.REQUIRED_FIELDS, [])

class UserManagerTest(TestCase):
    
    def test_create_user_normalizes_email(self):
        """Test that email is normalized when creating user"""
        email = 'Test@EXAMPLE.COM'
        user = User.objects.create_user(
            email=email,
            password='testpass123' #nosec
        )
        
        self.assertEqual(user.email, 'Test@example.com')  # Domain should be lowercase
        
    def test_create_superuser_with_required_flags(self):
        """Test that create_superuser sets required flags"""
        user = User.objects.create_superuser(
            email='admin@example.com',
            password='adminpass123' #nosec
        )
        
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)