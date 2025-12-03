from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (AdminDashboardReceivedView, AdminDashboardView,
                    DotsCategoryCreateView, DotsCategoryDetailView,
                    DotsCategoryWithLabelsView, DotsGivenUpdateAPIView,
                    DotsLabelCreateView, DotsLabelDetailView, DotsLabelViewSet,
                    DotsQualityUpdateAPIView, GiveDotsView,
                    UserDotsGivenDetailsPaginatedView,
                    UserDotsGivenDetailsView,
                    UserDotsReceivedDetailsPaginatedView,
                    UserDotsReceivedDetailsView, UserDotsSummaryView)

router = DefaultRouter()
router.register(r'csv/dots-label-upload', DotsLabelViewSet, basename='dots-label-upload')

urlpatterns = [
    path('', include(router.urls)),
    path('categories-with-labels/', DotsCategoryWithLabelsView.as_view(), name='categories-with-labels'),
    path('give-dots/', GiveDotsView.as_view(), name='give-dots'),
    path('dots/<int:pk>/edit/', DotsGivenUpdateAPIView.as_view(), name='dots-edit'),
    path('dots/<int:pk>/update-quality/', DotsQualityUpdateAPIView.as_view(), name='dots-quality-update'),
    
    
    path('users/<int:user_id>/summary/', UserDotsSummaryView.as_view(), name='user-dots-summary'),
    path('users/<int:user_id>/received/', UserDotsReceivedDetailsView.as_view(), name='user-dots-received'),
    path('users/<int:user_id>/received/paginated/', UserDotsReceivedDetailsPaginatedView.as_view(), name='user-dots-received-paginated'),
    path('users/<int:user_id>/given/paginated/', UserDotsGivenDetailsPaginatedView.as_view(), name='user-dots-given-paginated'),
    
    path('users/<int:user_id>/given/', UserDotsGivenDetailsView.as_view(), name='user-dots-given'),
    path('admin/categories/', DotsCategoryCreateView.as_view(), name='admin-categories-create'),
    path('admin/categories/<int:pk>/', DotsCategoryDetailView.as_view(), name='admin-categories-detail'),
    
    path('admin/labels/', DotsLabelCreateView.as_view(), name='admin-labels-create'),
    path('admin/labels/<int:pk>/', DotsLabelDetailView.as_view(), name='admin-labels-detail'),
    path('admin/dots-given-dashboard/', AdminDashboardView.as_view(), name='admin-dots-given-dashboard'),
    path('admin/dots-received-dashboard/', AdminDashboardReceivedView.as_view(), name='admin-dots-received-dashboard'),
]
