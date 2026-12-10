from django.contrib import admin
from unfold.admin import ModelAdmin
from .models import NoticeNote

@admin.register(NoticeNote)
class NoticeNoteAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('title', 'date', 'assigned_to', 'due_date', 'is_pinned', 'is_completed', 'created_by')
    list_filter = ('date', 'is_pinned', 'is_completed')
    search_fields = ('title', 'body', 'assigned_to')
