from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import NoticeNoteViewSet

router = DefaultRouter()
router.register(r'notes', NoticeNoteViewSet, basename='note')

urlpatterns = [
    path('', include(router.urls)),
]
