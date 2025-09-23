# services/email_service.py
import logging

import sib_api_v3_sdk
from django.conf import settings
from sib_api_v3_sdk.rest import ApiException

logger = logging.getLogger(__name__)

class PasswordResetEmailService:
    
    @staticmethod
    def send_reset_email(user_email, reset_token):
        try:
            # Configure Brevo API (same as your existing setup)
            configuration = sib_api_v3_sdk.Configuration()
            configuration.api_key['api-key'] = settings.BREVO_API_KEY
            api_instance = sib_api_v3_sdk.TransactionalEmailsApi(
                sib_api_v3_sdk.ApiClient(configuration)
            )
            
            # Create reset link for your frontend
            reset_link = f"{settings.FRONTEND_URL}?token={reset_token}&email={user_email}"
            
            email_body = f"""
Hello,

You requested to reset your password for your account. Click the link below to reset your password:

{reset_link}

This link will expire in 30 minutes for security reasons.

If you didn't request this password reset, please ignore this email.

Best regards,
Your Team
            """
            
            # Create email object
            email = sib_api_v3_sdk.SendSmtpEmail(
                to=[{"email": user_email}],
                sender={
                    "email": settings.DEFAULT_FROM_EMAIL, 
                    "name": "Internal Feedback App"
                },
                subject="Reset Your Password",
                text_content=email_body
            )
            
            # Send email
            api_response = api_instance.send_transac_email(email)
            logger.info(f"Password reset email sent to {user_email}: {api_response}")
            
            return True
            
        except ApiException as e:
            logger.error(f"Brevo API error: {e}")
            return False
        except Exception as e:
            logger.error(f"Email sending failed: {str(e)}")
            return False
        
class WelcomeEmailService:
    
    @staticmethod
    def send_welcome_email(user_email, user_first_name, user_last_name, user_password):
        try:
            # Configure Brevo API
            configuration = sib_api_v3_sdk.Configuration()
            configuration.api_key['api-key'] = settings.BREVO_API_KEY
            api_instance = sib_api_v3_sdk.TransactionalEmailsApi(
                sib_api_v3_sdk.ApiClient(configuration)
            )
            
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
            
            # Create email object
            email = sib_api_v3_sdk.SendSmtpEmail(
                to=[{"email": user_email}],
                sender={
                    "email": settings.DEFAULT_FROM_EMAIL, 
                    "name": "Internal Feedback App"
                },
                subject="Welcome to Internal Feedback App - Your Account Details",
                text_content=email_body
            )
            
            # Send email
            api_response = api_instance.send_transac_email(email)
            logger.info(f"Welcome email sent to {user_email}: {api_response}")
            
            return True
            
        except ApiException as e:
            logger.error(f"Brevo API error when sending welcome email: {e}")
            return False
        except Exception as e:
            logger.error(f"Welcome email sending failed: {str(e)}")
            return False