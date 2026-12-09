from rest_framework import serializers
from .models import Designation


class DesignationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Designation
        fields = ['id', 'name', 'default_role', 'is_active', 'created_at']
        read_only_fields = ['id', 'created_at']
