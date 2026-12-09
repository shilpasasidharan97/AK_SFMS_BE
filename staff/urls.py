from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    StaffProfileViewSet, AttendanceRecordViewSet,
    AdvanceLoanViewSet, SalarySlipViewSet
)

router = DefaultRouter()
router.register(r'staff', StaffProfileViewSet, basename='staff')
router.register(r'attendance', AttendanceRecordViewSet, basename='attendance')
router.register(r'advances', AdvanceLoanViewSet, basename='advance')
router.register(r'salary', SalarySlipViewSet, basename='salary')

urlpatterns = [
    path('', include(router.urls)),
]
