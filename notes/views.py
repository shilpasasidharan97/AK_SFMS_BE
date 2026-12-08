from rest_framework import viewsets
from users.permissions import IsManager
from .models import NoticeNote
from .serializers import NoticeNoteSerializer

class NoticeNoteViewSet(viewsets.ModelViewSet):
    queryset = NoticeNote.objects.all().order_by('-is_pinned', '-date')
    serializer_class = NoticeNoteSerializer
    permission_classes = [IsManager]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)
