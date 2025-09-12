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
            reset_link = f"{settings.FRONTEND_URL}/reset-password?token={reset_token}&email={user_email}"
            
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
                    "name": "Your App Name"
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