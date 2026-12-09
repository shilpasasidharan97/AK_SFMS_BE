from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    VendorViewSet,
    VendorPaymentViewSet,
    CustomerViewSet,
    CustomerSaleViewSet,
    CustomerPaymentViewSet,
)

router = DefaultRouter()
router.register(r'vendors', VendorViewSet, basename='vendor')
router.register(r'vendor-payments', VendorPaymentViewSet, basename='vendor-payment')
router.register(r'customers', CustomerViewSet, basename='customer')
router.register(r'customer-sales', CustomerSaleViewSet, basename='customer-sale')
router.register(r'customer-payments', CustomerPaymentViewSet, basename='customer-payment')

urlpatterns = [
    path('', include(router.urls)),
]
