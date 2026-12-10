from rest_framework import viewsets
from users.permissions import IsManager
from finance.audit_services import record_audit_log
from finance.notification_services import build_field_diff
from .models import NoticeNote
from .serializers import NoticeNoteSerializer

class NoticeNoteViewSet(viewsets.ModelViewSet):
    queryset = NoticeNote.objects.all().order_by('-is_pinned', '-date')
    serializer_class = NoticeNoteSerializer
    permission_classes = [IsManager]

    def perform_create(self, serializer):
        note = serializer.save(created_by=self.request.user)
        record_audit_log(
            self.request.user,
            f"Added notice note: {note.title}",
            'NoticeNote',
            note.id,
            details={
                'fields': {
                    'Title': note.title,
                    'Details': note.body or '—',
                    'Assigned To': note.assigned_to or '—',
                    'Due Date': str(note.due_date) if note.due_date else '—',
                    'Pinned': 'Yes' if note.is_pinned else 'No',
                }
            },
        )

    def perform_update(self, serializer):
        old = serializer.instance
        before = {
            'Title': old.title,
            'Completed': 'Yes' if old.is_completed else 'No',
            'Pinned': 'Yes' if old.is_pinned else 'No',
            'Assigned To': old.assigned_to or '—',
        }
        note = serializer.save()
        after = {
            'Title': note.title,
            'Completed': 'Yes' if note.is_completed else 'No',
            'Pinned': 'Yes' if note.is_pinned else 'No',
            'Assigned To': note.assigned_to or '—',
        }
        record_audit_log(
            self.request.user,
            f"Updated notice note: {note.title}",
            'NoticeNote',
            note.id,
            details=build_field_diff(before, after),
        )

    def perform_destroy(self, instance):
        nid, title = instance.id, instance.title
        snap = {'Title': title, 'Details': instance.body or '—', 'Assigned To': instance.assigned_to or '—'}
        instance.delete()
        record_audit_log(
            self.request.user,
            f"Deleted notice note: {title}",
            'NoticeNote',
            nid,
            details={'fields': snap},
        )
