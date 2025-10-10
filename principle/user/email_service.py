# services/email_service.py
import logging

from django.conf import settings
from postmarker.core import PostmarkClient

logger = logging.getLogger(__name__)

class PasswordResetEmailService:
    
    @staticmethod
    def send_reset_email(user_email, reset_token):
        try:
            # Initialize Postmark client
            postmark = PostmarkClient(server_token=settings.POSTMARK_API_KEY)
            
            # Create reset link for your frontend
            reset_link = f"{settings.FRONTEND_URL}?token={reset_token}&email={user_email}"
            
            email_body = f"""
Hello,

You requested to reset your password for your account. Click the link below to reset your password:

{reset_link}

This link will expire in 30 minutes for security reasons.

If you didn't request this password reset, please ignore this email.

Best regards,
Internal Feedback App Team
            """
            
            # Send email using Postmark
            response = postmark.emails.send(
                From=f"{settings.DEFAULT_FROM_NAME} <{settings.DEFAULT_FROM_EMAIL}>",
                To=user_email,
                Subject="Reset Your Password",
                TextBody=email_body
            )
            
            logger.info(f"Password reset email sent to {user_email}: {response}")
            return True
            
        except Exception as e:
            logger.error(f"Postmark email sending failed: {str(e)}")
            return False

class WelcomeEmailService:
    
    @staticmethod
    def send_welcome_email(user_email, user_first_name, user_last_name, user_password):
        try:
            # Initialize Postmark client
            postmark = PostmarkClient(server_token=settings.POSTMARK_API_KEY)
            
            login_url = f'https://internal-feedback-tool-fe.vercel.app/'
            
            email_body = f"""
Hello {user_first_name},

Welcome to the Internal Feedback App! Your account has been successfully created by an administrator.

Here are your login credentials:
• Email: {user_email}
• Password: {user_password}

You can access the application at: {login_url}

For security reasons, we recommend changing your password after your first login. You can do this by going to your profile settings once you're logged in.

If you have any questions or need assistance, please contact your administrator.

Best regards,
Internal Feedback App Team
            """
            
            # Send email using Postmark
            response = postmark.emails.send(
                From=f"{settings.DEFAULT_FROM_NAME} <{settings.DEFAULT_FROM_EMAIL}>",
                To=user_email,
                Subject="Welcome to Internal Feedback App - Your Account Details",
                TextBody=email_body
            )
            
            logger.info(f"Welcome email sent to {user_email}: {response}")
            return True
            
        except Exception as e:
            logger.error(f"Postmark welcome email sending failed: {str(e)}")
            return False