from django.contrib import admin
from .models import NoticeNote

@admin.register(NoticeNote)
class NoticeNoteAdmin(admin.ModelAdmin):
    list_display = ('title', 'date', 'assigned_to', 'due_date', 'is_pinned', 'is_completed', 'created_by')
    list_filter = ('date', 'is_pinned', 'is_completed')
    search_fields = ('title', 'body', 'assigned_to')
