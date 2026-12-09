from rest_framework import viewsets
from users.permissions import IsManager
from finance.audit_services import record_audit_log
from .models import NoticeNote
from .serializers import NoticeNoteSerializer

class NoticeNoteViewSet(viewsets.ModelViewSet):
    queryset = NoticeNote.objects.all().order_by('-is_pinned', '-date')
    serializer_class = NoticeNoteSerializer
    permission_classes = [IsManager]

    def perform_create(self, serializer):
        note = serializer.save(created_by=self.request.user)
        record_audit_log(self.request.user, f"Added notice note: {note.title}", 'NoticeNote', note.id)

    def perform_destroy(self, instance):
        nid, title = instance.id, instance.title
        instance.delete()
        record_audit_log(self.request.user, f"Deleted notice note: {title}", 'NoticeNote', nid)
