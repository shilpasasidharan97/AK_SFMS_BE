from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import DesignationViewSet, VendorTypeViewSet

router = DefaultRouter()
router.register(r'designations', DesignationViewSet, basename='designation')
router.register(r'vendor-types', VendorTypeViewSet, basename='vendor-type')

urlpatterns = [
    path('', include(router.urls)),
]
