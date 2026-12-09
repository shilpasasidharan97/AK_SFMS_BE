"""
URL configuration for config project.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include

admin.site.site_header = settings.ADMIN_SITE_HEADER
admin.site.site_title = settings.ADMIN_SITE_TITLE
admin.site.index_title = settings.ADMIN_INDEX_TITLE

urlpatterns = [
    path('admin/', admin.site.urls),
    # Auth endpoints route to users app
    path('api/v1/auth/', include('users.urls')),
    # System Defaults, Finance, Parties, Staff, and Notes endpoints route to their respective apps
    path('api/v1/', include('defaults.urls')),
    path('api/v1/', include('finance.urls')),
    path('api/v1/', include('parties.urls')),
    path('api/v1/', include('staff.urls')),
    path('api/v1/', include('notes.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
