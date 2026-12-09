from rest_framework import viewsets
from users.permissions import IsStaff, IsManager
from .models import Designation, VendorType
from .serializers import DesignationSerializer, VendorTypeSerializer


class DesignationViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read-only endpoint listing active staff designations configured in Django Super Admin.
    """
    queryset = Designation.objects.filter(is_active=True).order_by('name')
    serializer_class = DesignationSerializer
    permission_classes = [IsStaff]


class VendorTypeViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read-only endpoint listing active vendor types configured in Django Super Admin.
    """
    queryset = VendorType.objects.filter(is_active=True).order_by('name')
    serializer_class = VendorTypeSerializer
    permission_classes = [IsManager]
