from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import VendorViewSet, VendorPaymentViewSet

router = DefaultRouter()
router.register(r'vendors', VendorViewSet, basename='vendor')
router.register(r'vendor-payments', VendorPaymentViewSet, basename='vendor-payment')

urlpatterns = [
    path('', include(router.urls)),
]
