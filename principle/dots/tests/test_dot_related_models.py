# dots/tests.py
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase
from dots.models import (DotsCategory, DotsDetails, DotsGiven, DotsLabel,
                         DotType)

User = get_user_model()

class DotsCategoryTest(TestCase):
    
    def test_create_dots_category(self):
        """Test creating a dots category"""
        category = DotsCategory.objects.create(name="Creating Value")
        
        self.assertEqual(category.name, "Creating Value")
        self.assertEqual(str(category), "Creating Value")
        
    def test_category_name_max_length(self):
        """Test category name max length"""
        long_name = "x" * 101  # 101 characters
        category = DotsCategory(name=long_name)
        
        with self.assertRaises(ValidationError):
            category.full_clean()

class DotsLabelTest(TestCase):
    
    def setUp(self):
        """Set up test data"""
        self.category = DotsCategory.objects.create(name="Creating Value")
        
    def test_create_dots_label(self):
        """Test creating a dots label"""
        label = DotsLabel.objects.create(
            category=self.category,
            label="Envisioned a plan all the way through"
        )
        
        self.assertEqual(label.category, self.category)
        self.assertEqual(label.label, "Envisioned a plan all the way through")
        self.assertEqual(str(label), "Creating Value - Envisioned a plan all the way through")
        
    def test_dots_label_category_relationship(self):
        """Test relationship between label and category"""
        label1 = DotsLabel.objects.create(
            category=self.category,
            label="Delivered on promises made"
        )
        label2 = DotsLabel.objects.create(
            category=self.category,
            label="Came up with a better way"
        )
        
        # Test reverse relationship
        labels = self.category.dotslabel_set.all()
        self.assertIn(label1, labels)
        self.assertIn(label2, labels)
        self.assertEqual(labels.count(), 2)
        
    def test_label_cascade_delete(self):
        """Test that labels are deleted when category is deleted"""
        label = DotsLabel.objects.create(
            category=self.category,
            label="Test label"
        )
        
        self.category.delete()
        
        with self.assertRaises(DotsLabel.DoesNotExist):
            DotsLabel.objects.get(id=label.id)

class DotTypeTest(TestCase):
    
    def test_create_dot_type(self):
        """Test creating dot types"""
        thumbs_up = DotType.objects.create(type="thumbs_up")
        okay = DotType.objects.create(type="okay")
        loop = DotType.objects.create(type="loop")
        
        self.assertEqual(str(thumbs_up), "thumbs_up")
        self.assertEqual(str(okay), "okay")
        self.assertEqual(str(loop), "loop")
        
    def test_dot_type_max_length(self):
        """Test dot type max length"""
        long_type = "x" * 51  # 51 characters
        dot_type = DotType(type=long_type)
        
        with self.assertRaises(ValidationError):
            dot_type.full_clean()

class DotsGivenTest(TestCase):
    
    def setUp(self):
        """Set up test data"""
        self.giver = User.objects.create_user(
            email="giver@example.com",
            password="testpass123" #nosec
        )
        self.receiver = User.objects.create_user(
            email="receiver@example.com",
            password="testpass123" #nosec
        )
        
    def test_create_dots_given(self):
        """Test creating dots given record"""
        dots_given = DotsGiven.objects.create(
            giver=self.giver,
            receiver=self.receiver,
            comment="Great work on the project!"
        )
        
        self.assertEqual(dots_given.giver, self.giver)
        self.assertEqual(dots_given.receiver, self.receiver)
        self.assertEqual(dots_given.comment, "Great work on the project!")
        self.assertIsNotNone(dots_given.created_at)
        self.assertIsNotNone(dots_given.updated_at)
        
    def test_dots_given_string_representation(self):
        """Test string representation of dots given"""
        dots_given = DotsGiven.objects.create(
            giver=self.giver,
            receiver=self.receiver
        )
        
        expected_str = f"{self.giver.email} → {self.receiver.email}"
        self.assertEqual(str(dots_given), expected_str)
        
    def test_dots_given_without_comment(self):
        """Test creating dots given without comment"""
        dots_given = DotsGiven.objects.create(
            giver=self.giver,
            receiver=self.receiver
        )
        
        self.assertEqual(dots_given.comment, "")
        
    def test_dots_given_relationships(self):
        """Test relationships with users"""
        dots_given = DotsGiven.objects.create(
            giver=self.giver,
            receiver=self.receiver,
            comment="Excellent leadership!"
        )
        
        # Test reverse relationships
        given_dots = self.giver.dots_given_by.all()
        received_dots = self.receiver.dots_received_by.all()
        
        self.assertIn(dots_given, given_dots)
        self.assertIn(dots_given, received_dots)
        
    def test_self_dot_giving(self):
        """Test that user can give dots to themselves (if allowed)"""
        dots_given = DotsGiven.objects.create(
            giver=self.giver,
            receiver=self.giver,  # Same user
            comment="Self reflection"
        )
        
        self.assertEqual(dots_given.giver, dots_given.receiver)

class DotsDetailsTest(TestCase):
    
    def setUp(self):
        """Set up test data"""
        self.giver = User.objects.create_user(
            email="giver@example.com",
            password="testpass123" #nosec
        )
        self.receiver = User.objects.create_user(
            email="receiver@example.com",
            password="testpass123" #nosec
        )
        
        self.category = DotsCategory.objects.create(name="Creating Value")
        self.label = DotsLabel.objects.create(
            category=self.category,
            label="Envisioned a plan all the way through"
        )
        self.dot_type = DotType.objects.create(type="thumbs_up")
        
        self.dots_given = DotsGiven.objects.create(
            giver=self.giver,
            receiver=self.receiver,
            comment="Excellent planning skills!"
        )
        
    def test_create_dots_details(self):
        """Test creating dots details"""
        dots_detail = DotsDetails.objects.create(
            dot=self.dots_given,
            label=self.label,
            dot_type=self.dot_type
        )
        
        self.assertEqual(dots_detail.dot, self.dots_given)
        self.assertEqual(dots_detail.label, self.label)
        self.assertEqual(dots_detail.dot_type, self.dot_type)
        
    def test_dots_details_string_representation(self):
        """Test string representation of dots details"""
        dots_detail = DotsDetails.objects.create(
            dot=self.dots_given,
            label=self.label,
            dot_type=self.dot_type
        )
        
        expected_str = f"{self.label.label} - {self.dot_type.type}"
        self.assertEqual(str(dots_detail), expected_str)
        
    def test_multiple_details_for_one_transaction(self):
        """Test creating multiple details for one dots transaction"""
        # Create additional label and type
        label2 = DotsLabel.objects.create(
            category=self.category,
            label="Delivered on promises made"
        )
        dot_type2 = DotType.objects.create(type="okay")
        
        # Create multiple details for same transaction
        detail1 = DotsDetails.objects.create(
            dot=self.dots_given,
            label=self.label,
            dot_type=self.dot_type
        )
        detail2 = DotsDetails.objects.create(
            dot=self.dots_given,
            label=label2,
            dot_type=dot_type2
        )
        
        # Test reverse relationship
        details = self.dots_given.details.all()
        self.assertIn(detail1, details)
        self.assertIn(detail2, details)
        self.assertEqual(details.count(), 2)
        
    def test_dots_details_cascade_delete(self):
        """Test cascade delete when dots given is deleted"""
        dots_detail = DotsDetails.objects.create(
            dot=self.dots_given,
            label=self.label,
            dot_type=self.dot_type
        )
        
        self.dots_given.delete()
        
        with self.assertRaises(DotsDetails.DoesNotExist):
            DotsDetails.objects.get(id=dots_detail.id)

class DotsSystemIntegrationTest(TestCase):
    """Integration tests for the complete dots system"""
    
    def setUp(self):
        """Set up test data for integration tests"""
        # Create users
        self.user1 = User.objects.create_user(
            email="alice@example.com",
            password="testpass123", #nosec
            first_name="Alice"
        )
        self.user2 = User.objects.create_user(
            email="bob@example.com",
            password="testpass123", #nosec
            first_name="Bob"
        )
        
        # Create categories
        self.category1 = DotsCategory.objects.create(name="Creating Value")
        self.category2 = DotsCategory.objects.create(name="Communicating Well")
        
        # Create labels
        self.label1 = DotsLabel.objects.create(
            category=self.category1,
            label="Envisioned a plan all the way through"
        )
        self.label2 = DotsLabel.objects.create(
            category=self.category2,
            label="Listened well"
        )
        
        # Create dot types
        self.thumbs_up = DotType.objects.create(type="thumbs_up")
        self.okay = DotType.objects.create(type="okay")
        
    def test_complete_dots_transaction(self):
        """Test a complete dots giving transaction"""
        # Create dots transaction
        dots_given = DotsGiven.objects.create(
            giver=self.user1,
            receiver=self.user2,
            comment="Bob showed excellent leadership and communication in our project!"
        )
        
        # Add multiple details to the transaction
        detail1 = DotsDetails.objects.create(
            dot=dots_given,
            label=self.label1,
            dot_type=self.thumbs_up
        )
        detail2 = DotsDetails.objects.create(
            dot=dots_given,
            label=self.label2,
            dot_type=self.okay
        )
        
        # Verify the complete transaction
        self.assertEqual(dots_given.details.count(), 2)
        self.assertEqual(dots_given.giver.email, "alice@example.com")
        self.assertEqual(dots_given.receiver.email, "bob@example.com")
        
        # Test getting all dots received by user2
        received_dots = DotsGiven.objects.filter(receiver=self.user2)
        self.assertEqual(received_dots.count(), 1)
        
        # Test getting all dots given by user1
        given_dots = DotsGiven.objects.filter(giver=self.user1)
        self.assertEqual(given_dots.count(), 1)
        
    def test_user_dots_summary(self):
        """Test getting summary of user's dots activity"""
        # Create multiple transactions
        dots1 = DotsGiven.objects.create(
            giver=self.user1,
            receiver=self.user2,
            comment="Great work!"
        )
        DotsDetails.objects.create(
            dot=dots1,
            label=self.label1,
            dot_type=self.thumbs_up
        )
        
        dots2 = DotsGiven.objects.create(
            giver=self.user2,
            receiver=self.user1,
            comment="Thank you!"
        )
        DotsDetails.objects.create(
            dot=dots2,
            label=self.label2,
            dot_type=self.okay
        )
        
        # Test user1's activity
        user1_given = DotsGiven.objects.filter(giver=self.user1).count()
        user1_received = DotsGiven.objects.filter(receiver=self.user1).count()
        
        self.assertEqual(user1_given, 1)
        self.assertEqual(user1_received, 1)