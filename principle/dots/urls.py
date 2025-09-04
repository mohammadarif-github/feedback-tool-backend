from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import DotsCategoryWithLabelsView, DotsLabelViewSet, GiveDotsView

router = DefaultRouter()
router.register(r'csv/dots-label-upload', DotsLabelViewSet, basename='dots-label-upload')

urlpatterns = [
    path('', include(router.urls)),
    path('categories-with-labels/', DotsCategoryWithLabelsView.as_view(), name='categories-with-labels'),
    path('give-dots/', GiveDotsView.as_view(), name='give-dots'),
]
