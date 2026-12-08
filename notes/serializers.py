from rest_framework import serializers
from .models import NoticeNote
from users.serializers import UserSerializer

class NoticeNoteSerializer(serializers.ModelSerializer):
    created_by_detail = UserSerializer(source='created_by', read_only=True)

    class Meta:
        model = NoticeNote
        fields = ['id', 'date', 'title', 'body', 'is_pinned', 'assigned_to', 'due_date', 'is_completed', 'created_by', 'created_by_detail']
        read_only_fields = ['id', 'created_by']
