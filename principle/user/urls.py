from django.urls import include, path

from . import views

urlpatterns = [
   path('login/', views.CustomTokenObtainPairView.as_view(), name='login'),
   path('token/refresh/', views.TokenRefreshView.as_view(), name='token_refresh'),
   path('profile/', views.ProfileView.as_view(), name='profile'),
   path('change-password/', views.ChangePasswordView.as_view(), name='change_password'),
   path('logout/', views.LogoutView.as_view(), name='logout'),
   path('admin/users/', views.AdminUserListView.as_view(), name='admin_user_list'),
   path('admin/users/create/', views.AdminUserCreateView.as_view(), name='admin_user_create'),
   path('admin/users/<int:user_id>/', views.AdminUserDetailView.as_view(), name='admin_user_detail'),
   path('admin/users/<int:user_id>/reset-password/', views.AdminResetPasswordView.as_view(), name='admin_reset_password'),
   path('all-users/', views.UserListView.as_view(), name='all_users'),
   path('auth/forget-password/', views.ForgotPasswordView.as_view(), name='forget_password'),
   path('auth/reset-password/', views.ResetPasswordView.as_view(), name='reset_password'),
   path('notifications/', views.NotificationListAPIView.as_view(), name='notification-list'),
   path('notifications/mark-all-read/', views.MarkAllNotificationsReadAPIView.as_view(), name='mark-all-notifications-read'),
]
