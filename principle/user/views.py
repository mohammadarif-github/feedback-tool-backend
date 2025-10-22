import jwt
import structlog
from core.permissions import IsBusinessAdmin
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from dots.models import DotsDetails
from drf_spectacular.openapi import OpenApiResponse
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.views import \
    TokenRefreshView as BaseTokenRefreshView

from .cache_utils import UserCache
from .email_service import PasswordResetEmailService, WelcomeEmailService
from .models import (BlacklistedAccessToken, Notification, PasswordResetToken,
                     User)
from .serializers import (AdminPasswordResetSerializer,
                          ChangePasswordSerializer,
                          CustomTokenObtainPairSerializer,
                          ForgotPasswordSerializer, LogoutSerializer,
                          MarkAllReadResponseSerializer,
                          NotificationListSerializer, NotificationSerializer,
                          ResetPasswordSerializer,
                          TokenRefreshResponseSerializer,
                          TokenRefreshSerializer, UserCreateSerializer,
                          UserListSerializer, UserProfileSerializer,
                          UserUpdateSerializer)

logger = structlog.get_logger("api.business")
security_logger = structlog.get_logger("api.security")
audit_logger = structlog.get_logger("api.audit")


class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer

class TokenRefreshView(BaseTokenRefreshView):
    @extend_schema(
        request=TokenRefreshSerializer,
        responses={200: TokenRefreshResponseSerializer},
        summary="Refresh JWT Token"
    )
    
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

class ProfileView(APIView):
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        summary="Get user profile",
        description="Retrieve the current user's profile information",
        responses={200: UserProfileSerializer}
    )
    def get(self, request):
        logger.info(f"Profile accessed by user {request.user.email}")
        serializer = UserProfileSerializer(request.user)
        return Response(serializer.data)
    
    @extend_schema(
        summary="Update user profile",
        description="Update user's first name and/or last name",
        request=UserUpdateSerializer,
        responses={200: UserUpdateSerializer},
        examples=[
            OpenApiExample('Update both names', value={'first_name': 'John', 'last_name': 'Doe'}),
            OpenApiExample('Update first name only', value={'first_name': 'John'}),
            OpenApiExample('Update last name only', value={'last_name': 'Smith'})
        ]
    )
    def patch(self, request):
        if 'is_active' in request.data and not request.data['is_active']:
            can_proceed, error_message = request.user.can_be_deactivated_or_deleted()
            if not can_proceed:
                return Response({'error': error_message}, status=status.HTTP_400_BAD_REQUEST)
        
        serializer = UserUpdateSerializer(request.user, data=request.data, partial=True)
        if serializer.is_valid():
            old_data = f"{request.user.first_name} {request.user.last_name}"
            serializer.save()
            new_data = f"{request.user.first_name} {request.user.last_name}"
            audit_logger.info(f"Profile updated by {request.user.email}: '{old_data}' -> '{new_data}'")
            return Response(UserProfileSerializer(request.user).data)  # Return full profile
        
        logger.warning(f"Profile update failed for {request.user.email} - validation errors: {serializer.errors}")
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class UserListView(APIView):
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        summary="List all users",
        description="Get list of all active users (excluding current user and system users)",
        responses={200: UserProfileSerializer(many=True)}
    )
    def get(self, request):
        users = User.objects.filter(
            is_active=True
        ).exclude(
            id=request.user.id
        ).exclude(
            role='system'
        ).order_by('first_name', 'last_name')

        serializer = UserProfileSerializer(users, many=True)
        return Response(serializer.data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'post_apis'
    
    @extend_schema(
        summary="Change password",
        description="Change the current user's password",
        request=ChangePasswordSerializer,
        responses={
            200: OpenApiResponse(
                description="Password changed successfully",
                examples=[
                    OpenApiExample(
                        'Success',
                        value={'message': 'Password changed successfully'}
                    )
                ]
            ),
            400: OpenApiResponse(
                description="Invalid password or validation errors",
                examples=[
                    OpenApiExample(
                        'Invalid old password',
                        value={'error': 'Invalid old password'}
                    )
                ]
            ),
            401: OpenApiResponse(description="Authentication required")
        },
        examples=[
            OpenApiExample(
                'Change password request',
                value={
                    'old_password': 'currentpass123',
                    'new_password': 'newpass123',
                    'confirm_password': 'newpass123'
                },
                request_only=True
            )
        ]
    )
    def post(self, request):
        user_email = request.user.email
        security_logger.info(f"Password change attempt for user {user_email}")
        
        serializer = ChangePasswordSerializer(
            data=request.data, 
            context={'user': request.user}  # Pass user for validation
        )
        if serializer.is_valid():
            # Only business logic validation here
            if not request.user.check_password(serializer.validated_data['old_password']):
                security_logger.warning(f"Password change failed for {user_email} - invalid old password")
                return Response({'error': 'Invalid old password'}, 
                            status=status.HTTP_400_BAD_REQUEST)
            
            # No more validation needed - serializer handled it
            request.user.set_password(serializer.validated_data['new_password'])
            request.user.save()
            security_logger.info(f"Password changed successfully for user {user_email}")
            return Response({'message': 'Password changed successfully'})
        
        security_logger.warning(f"Password change failed for {user_email} - validation errors: {serializer.errors}")
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class LogoutView(APIView):
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        summary="Logout user",
        description="Logout user by blacklisting both refresh and access tokens",
        request=LogoutSerializer,
        responses={
            200: OpenApiResponse(description="Logout successful"),
            400: OpenApiResponse(description="Invalid token"),
            500: OpenApiResponse(description="Server error")
        }
    )
    def post(self, request):
        user_email = getattr(request.user, 'email', 'unknown')
        
        serializer = LogoutSerializer(data=request.data)
        if not serializer.is_valid():
            logger.warning(f"Logout failed for {user_email} - invalid data")
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        access_token_blacklisted = False
        
        try:
            # FIRST: Always blacklist current access token (since they're authenticated)
            auth_header = request.META.get('HTTP_AUTHORIZATION')
            if auth_header and auth_header.startswith('Bearer '):
                access_token = auth_header.split(' ')[1]
                
                try:
                    # Decode to get JTI and expiration
                    payload = jwt.decode(
                        access_token,
                        settings.SECRET_KEY,
                        algorithms=['HS256']
                    )
                    
                    jti = payload.get('jti')
                    exp = payload.get('exp')
                    
                    if jti and exp:
                        # Convert exp timestamp to datetime
                        expires_at = timezone.datetime.fromtimestamp(exp, tz=timezone.utc)
                        
                        # Create blacklist entry (avoid duplicates)
                        BlacklistedAccessToken.objects.get_or_create(
                            jti=jti,
                            defaults={
                                'user': request.user,
                                'expires_at': expires_at
                            }
                        )
                        
                        access_token_blacklisted = True
                        logger.info(f"Access token blacklisted for {user_email}")
                
                except jwt.DecodeError:
                    logger.warning(f"Could not decode access token for {user_email}")
                except Exception as e:
                    logger.error(f"Error blacklisting access token for {user_email}: {str(e)}")
            
            # SECOND: Validate and blacklist refresh token
            refresh_token = serializer.validated_data['refresh']
            token = RefreshToken(refresh_token)
            token.blacklist()
            
            logger.info(f"User {user_email} logged out successfully - both tokens blacklisted")
            return Response({'message': 'Logout successful'}, status=status.HTTP_200_OK)
            
        except TokenError as e:
            # Handle refresh token errors - be explicit about the issue
            error_message = str(e).lower()
            
            if any(word in error_message for word in ['blacklisted', 'expired']):
                # Token was already blacklisted/expired - this is acceptable
                logger.info(f"User {user_email} logout - refresh token already invalid: {str(e)}")
                return Response({'message': 'Logout successful'}, status=status.HTTP_200_OK)
            else:
                # Invalid/malformed token - this should be an error
                logger.warning(f"User {user_email} logout failed - invalid refresh token: {str(e)}")
                return Response(
                    {'error': 'Invalid refresh token provided'}, 
                    status=status.HTTP_400_BAD_REQUEST
                )
                
        except Exception as e:
            logger.error(f"Unexpected logout error for {user_email}: {str(e)}")
            return Response({'error': 'An error occurred during logout'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class AdminUserCreateView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]
    
    @extend_schema(
        summary="Create new user (Admin only)",
        description="Admin can create new users with initial password and role",
        request=UserCreateSerializer,
        responses={
            201: UserListSerializer,
            400: OpenApiResponse(description="Validation errors"),
            403: OpenApiResponse(description="Admin access required")
        },
        examples=[
            OpenApiExample(
                'Create user request',
                value={
                    'email': 'newuser@example.com',
                    'first_name': 'John',
                    'last_name': 'Doe',
                    'role': 'team_member',
                    'password': 'securepass123',
                    'confirm_password': 'securepass123'
                },
                request_only=True
            )
        ]
    )
    def post(self, request):
        admin_email = request.user.email
        audit_logger.info(f"Admin user creation initiated by {admin_email}")
        
        serializer = UserCreateSerializer(data=request.data)
        if serializer.is_valid():
            # Capture the plain text password before it gets hashed
            plain_password = serializer.validated_data['password']
            user_email = serializer.validated_data['email']
            user_first_name = serializer.validated_data['first_name']
            user_last_name = serializer.validated_data['last_name']
            
            # Create the user
            user = serializer.save()
            audit_logger.info(f"New user created by admin {admin_email}: {user_email} (ID: {user.id})")
            
            # Send welcome email with credentials
            try:
                email_sent = WelcomeEmailService.send_welcome_email(
                    user_email=user_email,
                    user_first_name=user_first_name,
                    user_last_name=user_last_name,
                    user_password=plain_password
                )
                
                if email_sent:
                    logger.info(f"Welcome email sent successfully to {user_email}")
                else:
                    logger.warning(f"Failed to send welcome email to {user_email}")
                    
            except Exception as e:
                logger.error(f"Error sending welcome email to {user_email}: {str(e)}")
                # Continue with user creation even if email fails
            
            return Response(
                UserListSerializer(user).data, 
                status=status.HTTP_201_CREATED
            )
        
        audit_logger.warning(f"Admin user creation failed by {admin_email} - validation errors: {serializer.errors}")
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class AdminUserListView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]
    
    @extend_schema(
        summary="List all users (Admin only)",
        description="Get list of all users in the system",
        responses={200: UserListSerializer(many=True)}
    )
    def get(self, request):
        users = User.objects.all().order_by('first_name', 'last_name')
        serializer = UserListSerializer(users, many=True)
        return Response(serializer.data)

class AdminUserDetailView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]
    
    def get_object(self, user_id):
        try:
            return User.objects.get(id=user_id)
        except User.DoesNotExist:
            return None
    
    @extend_schema(
        summary="Get user details (Admin only)",
        description="Get detailed information about a specific user",
        responses={
            200: UserListSerializer,
            404: OpenApiResponse(description="User not found")
        }
    )
    def get(self, request, user_id):
        user = self.get_object(user_id)
        if not user:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)
        
        serializer = UserListSerializer(user)
        return Response(serializer.data)
    
    @extend_schema(
        summary="Update user (Admin only)",
        description="Admin can update user's name, role, and active status",
        request=UserUpdateSerializer,
        responses={
            200: UserListSerializer,
            404: OpenApiResponse(description="User not found")
        }
    )
    def patch(self, request, user_id):
        user = self.get_object(user_id)
        if not user:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)
        
        serializer = UserUpdateSerializer(user, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(UserListSerializer(user).data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    @extend_schema(
    summary="Delete user (Admin only)",
    description="Admin can delete a user from the system. This action cannot be undone.",
    responses={
        200: OpenApiResponse(
            description="User deleted successfully",
            examples=[OpenApiExample('Success', value={'message': 'User deleted successfully'})]
        ),
        404: OpenApiResponse(description="User not found")
        }
    )
    def delete(self, request, user_id):
        user = self.get_object(user_id)
        if not user:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)
        
        can_proceed, error_message = user.can_be_deactivated_or_deleted()
        if not can_proceed:
            return Response({'error': error_message}, status=status.HTTP_400_BAD_REQUEST)
        
        user_email = user.email
        
        user.delete()

        return Response({
            'message': f'User {user_email} deleted successfully'
        }, status=status.HTTP_200_OK)

class AdminResetPasswordView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'post_apis'
    
    @extend_schema(
        summary="Reset user password (Admin only)",
        description="Admin can reset any user's password",
        request=AdminPasswordResetSerializer,  # Use serializer instead of inline schema
        responses={
            200: OpenApiResponse(
                description="Password reset successfully",
                examples=[OpenApiExample('Success', value={'message': 'Password reset successfully'})]
            ),
            400: OpenApiResponse(description="Validation errors"),
            404: OpenApiResponse(description="User not found")
        },
        examples=[
            OpenApiExample(
                'Reset password request',
                value={
                    'new_password': 'newpassword123',
                    'confirm_password': 'newpassword123'
                },
                request_only=True
            )
        ]
    )
    def post(self, request, user_id):
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)
        
        serializer = AdminPasswordResetSerializer(
            data=request.data, 
            context={'user': user}
        )
        if serializer.is_valid():
            user.set_password(serializer.validated_data['new_password'])
            user.save()
            return Response({'message': 'Password reset successfully'})
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'email_apis'
    
    @extend_schema(
        summary="Request password reset",
        description="Send a password reset email to the user. Returns success message regardless of whether email exists (security).",
        request=ForgotPasswordSerializer,
        responses={
            200: OpenApiResponse(
                description="Password reset email sent successfully",
                examples=[
                    OpenApiExample(
                        'Success',
                        value={'message': 'Password reset email sent'}
                    )
                ]
            ),
            400: OpenApiResponse(
                description="Validation errors",
                examples=[
                    OpenApiExample(
                        'Missing email',
                        value={'error': 'Email is required'}
                    )
                ]
            ),
            500: OpenApiResponse(
                description="Email service error",
                examples=[
                    OpenApiExample(
                        'Email failed',
                        value={'error': 'Failed to send email'}
                    )
                ]
            )
        },
        examples=[
            OpenApiExample(
                'Forgot password request',
                value={
                    'email': 'user@example.com'
                },
                request_only=True
            )
        ]
    )
    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        
        if not serializer.is_valid():
            security_logger.warning(f"Password reset request failed - validation errors: {serializer.errors}")
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        email = serializer.validated_data['email']
        security_logger.info(f"Password reset requested for email: {email}")
        
        try:
            user = User.objects.get(email=email)
            
            # Invalidate existing tokens
            PasswordResetToken.objects.filter(
                user=user, 
                is_used=False
            ).update(is_used=True)
            
            # Create new token
            reset_token = PasswordResetToken.objects.create(user=user)
            security_logger.info(f"Password reset token created for user {email}")
            
            email_sent = PasswordResetEmailService.send_reset_email(
                email, 
                reset_token.token
            )
            
            if email_sent:
                security_logger.info(f"Password reset email sent successfully to {email}")
                return Response(
                    {'message': 'Password reset email sent'}, 
                    status=status.HTTP_200_OK
                )
            else:
                security_logger.error(f"Failed to send password reset email to {email}")
                return Response(
                    {'error': 'Failed to send email'}, 
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
                
        except User.DoesNotExist:
            # Don't reveal if email exists or not (security)
            security_logger.warning(f"Password reset requested for non-existent email: {email}")
            return Response(
                {'message': 'Password reset email sent'}, 
                status=status.HTTP_200_OK
            )


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    
    @extend_schema(
        summary="Reset password with token",
        description="Reset user password using the token received via email. Password must meet complexity requirements.",
        request=ResetPasswordSerializer,
        responses={
            200: OpenApiResponse(
                description="Password reset successfully",
                examples=[
                    OpenApiExample(
                        'Success',
                        value={'message': 'Password reset successfully'}
                    )
                ]
            ),
            400: OpenApiResponse(
                description="Validation or token errors",
                examples=[
                    OpenApiExample(
                        'Missing fields',
                        value={'error': 'Token, email, new password and confirm password are required'}
                    ),
                    OpenApiExample(
                        'Passwords mismatch',
                        value={'error': 'Passwords do not match'}
                    ),
                    OpenApiExample(
                        'Password validation',
                        value={'error': ['Password must contain at least one uppercase letter.']}
                    ),
                    OpenApiExample(
                        'Invalid token',
                        value={'error': 'Token is expired or invalid'}
                    ),
                    OpenApiExample(
                        'Invalid credentials',
                        value={'error': 'Invalid token or email'}
                    )
                ]
            )
        },
        examples=[
            OpenApiExample(
                'Reset password request',
                value={
                    'token': 'abcd1234567890efgh',
                    'email': 'user@example.com',
                    'new_password': 'NewSecure123!',
                    'confirm_password': 'NewSecure123!'
                },
                request_only=True
            )
        ]
    )
    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        
        if not serializer.is_valid():
            security_logger.warning(f"Password reset failed - validation errors: {serializer.errors}")
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        # Get validated data
        token = serializer.validated_data['token']
        email = serializer.validated_data['email']
        new_password = serializer.validated_data['new_password']
        
        security_logger.info(f"Password reset attempt with token for email: {email}")
        
        try:
            user = User.objects.get(email=email)
            reset_token = PasswordResetToken.objects.get(token=token, user=user)
            
            if not reset_token.is_valid:
                security_logger.warning(f"Password reset failed for {email} - expired or invalid token")
                return Response(
                    {'error': 'Token is expired or invalid'}, 
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Update password using set_password (triggers validation)
            user.set_password(new_password)
            user.save()
            
            # Mark token as used
            reset_token.is_used = True
            reset_token.save()
            
            security_logger.info(f"Password reset completed successfully for user {email}")
            return Response(
                {'message': 'Password reset successfully'}, 
                status=status.HTTP_200_OK
            )
            
        except (User.DoesNotExist, PasswordResetToken.DoesNotExist):
            security_logger.warning(f"Password reset failed for {email} - invalid token or email")
            return Response(
                {'error': 'Invalid token or email'}, 
                status=status.HTTP_400_BAD_REQUEST
            )

class NotificationListAPIView(APIView):
    """
    Get all unread notifications for the authenticated user
    """
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        summary="Get unread user notifications",
        description="Retrieve all unread notifications for the authenticated user with dot counts",
        responses={
            200: OpenApiResponse(
                response=NotificationListSerializer,
                description="List of unread notifications with counts"
            )
        }
    )
    def get(self, request):
        try:
            queryset = Notification.objects.filter(
                recipient=request.user,
                is_read=False  # Only unread notifications
            ).select_related(
                'dots_given__giver',
                'dots_given'
            ).prefetch_related(
                'dots_given__details__dot_type'
            ).order_by('-created_at')
            
            # Get unread count
            unread_count = queryset.count()
            
            # Serialize notifications
            serializer = NotificationSerializer(queryset, many=True, context={'request': request})
            
            response_data = {
                'unread_count': unread_count,
                'notifications': serializer.data
            }
            
            return Response(response_data, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Error fetching notifications for user {request.user.id}: {str(e)}")
            return Response(
                {'error': 'Failed to fetch notifications'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class MarkAllNotificationsReadAPIView(APIView):
    """
    Mark all notifications as read for the authenticated user
    """
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        summary="Mark all notifications as read",
        description="Mark all unread notifications as read for the authenticated user",
        responses={
            200: OpenApiResponse(
                response=MarkAllReadResponseSerializer,
                description="Successfully marked notifications as read"
            )
        }
    )
    def post(self, request):
        try:
            # Update all unread notifications for the user
            updated_count = Notification.objects.filter(
                recipient=request.user,
                is_read=False
            ).update(is_read=True)
            
            response_data = {
                'message': f'Successfully marked {updated_count} notifications as read',
                'marked_count': updated_count
            }
            
            logger.info(f"User {request.user.id} marked {updated_count} notifications as read")
            
            return Response(response_data, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Error marking notifications as read for user {request.user.id}: {str(e)}")
            return Response(
                {'error': 'Failed to mark notifications as read'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )