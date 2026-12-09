from rest_framework import viewsets
from users.permissions import IsStaff
from .models import Designation
from .serializers import DesignationSerializer


class DesignationViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read-only endpoint listing active staff designations configured in Django Super Admin.
    """
    queryset = Designation.objects.filter(is_active=True).order_by('name')
    serializer_class = DesignationSerializer
    permission_classes = [IsStaff]
